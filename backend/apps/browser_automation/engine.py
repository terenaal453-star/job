import asyncio
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
import logging
from pathlib import Path
import re
from typing import Any
from urllib.parse import urlparse

from django.conf import settings
from django.utils import timezone
from playwright.sync_api import sync_playwright

from apps.candidate_memory.services import record_memory_usage, resolve_question_answer
from core.security import sanitize_untrusted_text
from .adapters import AdapterProfile, select_adapter
from .browser_manager import get_browser_environment
from .field_verifier import (
    READ_ACTUAL_VALUE_JS,
    SET_REACT_VALUE_JS,
    mask_preview_value,
    verify_field_value,
)
from .live_preview import init_live_state, update_live_state, upsert_field_status
from .models import BrowserSessionReference

logger = logging.getLogger(__name__)


@dataclass
class AutomationResult:
    outcome: str  # submitted | submission_uncertain | waiting_for_info | manual_handoff | failed
    adapter_code: str
    confirmation_reference: str = ""
    submission_evidence: dict[str, Any] = field(default_factory=dict)
    missing_questions: list[dict[str, Any]] = field(default_factory=list)
    filled_answers: list[dict[str, Any]] = field(default_factory=list)
    pause_reason: str = ""
    error_message: str = ""
    handoff_payload: dict[str, Any] = field(default_factory=dict)
    workflow_state: dict[str, Any] = field(default_factory=dict)
    logs: list[dict[str, Any]] = field(default_factory=list)


INSPECT_FIELDS_JS = r"""
() => {
  const isVisible = (el) => {
    const style = window.getComputedStyle(el);
    if (style.display === 'none' || style.visibility === 'hidden' || style.opacity === '0') return false;
    const rect = el.getBoundingClientRect();
    return rect.width > 0 || rect.height > 0 || el.type === 'file';
  };

  const getLabel = (el) => {
    if (el.getAttribute('aria-label')) return el.getAttribute('aria-label').trim();
    const labelledBy = el.getAttribute('aria-labelledby');
    if (labelledBy) {
      const ref = document.getElementById(labelledBy);
      if (ref && ref.innerText) return ref.innerText.trim();
    }
    if (el.id) {
      const lbl = document.querySelector(`label[for="${CSS.escape(el.id)}"]`);
      if (lbl && lbl.innerText) return lbl.innerText.trim();
    }
    const parentLabel = el.closest('label');
    if (parentLabel && parentLabel.innerText) {
      return parentLabel.innerText.trim();
    }
    const group = el.closest('.form-group, .field, .question, fieldset, div');
    if (group) {
      const lbl = group.querySelector('label, legend, .question-label');
      if (lbl && lbl.innerText && lbl.innerText.trim().length < 220) {
        return lbl.innerText.trim();
      }
    }
    return (el.placeholder || el.name || el.id || '').trim();
  };

  const elements = Array.from(document.querySelectorAll('input, textarea, select'));
  const fields = [];
  const seenRadioNames = new Set();

  elements.forEach((el, idx) => {
    if (el.disabled) return;
    const tag = el.tagName.toLowerCase();
    const type = tag === 'select' ? 'select' : (tag === 'textarea' ? 'textarea' : (el.type || 'text').toLowerCase());
    if (['hidden', 'submit', 'button', 'reset', 'image'].includes(type)) return;
    if (!isVisible(el)) return;

    if (type === 'radio') {
      const rName = el.name || `radio_${idx}`;
      if (seenRadioNames.has(rName)) return;
      seenRadioNames.add(rName);
      const radios = Array.from(document.querySelectorAll(`input[type="radio"][name="${CSS.escape(rName)}"]`));
      const options = radios.map(r => {
        const lbl = r.id ? document.querySelector(`label[for="${CSS.escape(r.id)}"]`) : r.closest('label');
        return (lbl ? lbl.innerText.trim() : r.value).trim();
      }).filter(Boolean);
      const fs = el.closest('fieldset, .form-group, .question');
      const legend = fs ? fs.querySelector('legend, .question-label, label') : null;
      const qLabel = (legend ? legend.innerText.trim() : '') || rName;
      const req = radios.some(r => r.required || r.getAttribute('aria-required') === 'true') || qLabel.includes('*');
      fields.push({
        field_key: rName,
        selector: `input[type="radio"][name="${CSS.escape(rName)}"]`,
        field_type: 'radio',
        label: qLabel,
        required: req,
        options: options,
        current_value: (radios.find(r => r.checked) || {}).value || '',
      });
      return;
    }

    const label = getLabel(el);
    let selector = '';
    if (el.id) selector = `#${CSS.escape(el.id)}`;
    else if (el.name) selector = `${tag}[name="${CSS.escape(el.name)}"]`;
    else selector = `${tag}:nth-of-type(${idx + 1})`;

    let options = [];
    if (tag === 'select') {
      options = Array.from(el.options).map(o => o.text.trim()).filter(t => t && !/^--?\s*select/i.test(t));
    }

    const req = el.required || el.getAttribute('aria-required') === 'true' || label.includes('*');
    fields.push({
      field_key: el.name || el.id || `field_${idx}`,
      selector,
      field_type: type,
      label,
      required: req,
      options,
      current_value: type === 'checkbox' ? (el.checked ? 'checked' : '') : (el.value || ''),
    });
  });
  return fields;
}
"""


def _detect_security_gate(page) -> tuple[bool, str]:
    """Detect CAPTCHA, OTP, 2FA, or blocking login wall without ever bypassing it."""
    captcha_selectors = [
        "iframe[src*='recaptcha']",
        "iframe[src*='hcaptcha']",
        "iframe[src*='challenges.cloudflare.com']",
        ".g-recaptcha",
        ".h-captcha",
        ".cf-turnstile",
        "[data-captcha='true']",
        "[data-testid='captcha-challenge']",
    ]
    for sel in captcha_selectors:
        try:
            if page.locator(sel).first.is_visible(timeout=300):
                return True, "CAPTCHA or anti-bot verification detected; manual completion required."
        except Exception:
            pass

    body_text = ""
    try:
        body_text = (page.inner_text("body") or "")[:6000].lower()
    except Exception:
        pass

    if any(p in body_text for p in ["verify you are human", "complete the captcha", "i am not a robot", "enter the otp", "two-factor authentication"]):
        return True, "Human verification / OTP / 2FA challenge detected on page."

    # Check if blocked by a login wall (password field visible and no resume/file upload or email application fields)
    try:
        has_pw = page.locator("input[type='password']").first.is_visible(timeout=300)
        has_file = page.locator("input[type='file']").count() > 0
        if has_pw and not has_file:
            return True, "Login authentication required before accessing application form."
    except Exception:
        pass

    return False, ""


def _build_handoff_payload(user, job, resume_path: str, adapter: AdapterProfile) -> dict[str, Any]:
    from apps.candidates.models import CandidateProfile

    profile = CandidateProfile.objects.filter(user=user).first()
    answers = []
    if profile:
        answers.extend([
            {"question": "Full Name", "answer": profile.full_name},
            {"question": "Email", "answer": profile.email or user.email},
            {"question": "Phone", "answer": profile.phone},
            {"question": "Location", "answer": profile.location},
            {"question": "College / University", "answer": profile.college_university},
            {"question": "Degree & Graduation", "answer": f"{profile.degree} {profile.branch} ({profile.graduation_year or ''})".strip()},
            {"question": "CGPA / Percentage", "answer": profile.cgpa_or_percentage},
            {"question": "Links", "answer": profile.portfolio_links},
        ])
    for mem in user.candidate_memories.filter(verification_status__in=["verified", "corrected"])[:20]:
        answers.append({"question": mem.original_question, "answer": mem.answer})

    return {
        "apply_url": job.apply_url,
        "adapter": adapter.code,
        "reason": adapter.notes,
        "resume_filename": Path(resume_path).name if resume_path else "",
        "prepared_answers": [a for a in answers if a.get("answer")],
    }


def _find_visible_button(page, selectors: list[str]):
    for sel in selectors:
        try:
            loc = page.locator(sel).first
            if loc.is_visible(timeout=400):
                return loc
        except Exception:
            continue
    return None


def _verify_submission_result(page, initial_url: str, adapter: AdapterProfile) -> tuple[str, str, dict[str, Any]]:
    """
    Verify actual submission outcome using DOM confirmation elements, URL changes,
    confirmation text, and absence of validation errors. Never guesses Submitted blindly.
    """
    try:
        page.wait_for_load_state("networkidle", timeout=5000)
    except Exception:
        pass
    try:
        page.wait_for_timeout(500)
    except Exception:
        pass

    final_url = page.url
    try:
        body_text = (page.inner_text("body") or "")[:8000]
    except Exception:
        body_text = ""
    body_low = body_text.lower()

    # Check validation error indicators
    error_selectors = ["[aria-invalid='true']", ".field-error", ".error-message", "[data-error='true']"]
    for esel in error_selectors:
        try:
            el = page.locator(esel).first
            if el.is_visible(timeout=200):
                err_txt = (el.inner_text() or "").strip()
                if err_txt:
                    return "failed", "", {"final_url": final_url, "validation_error": err_txt}
        except Exception:
            pass

    if any(err in body_low for err in ["this field is required", "please fix the errors", "submission failed"]):
        return "failed", "", {"final_url": final_url, "validation_error": body_text[:300]}

    # Check strong confirmation indicators
    conf_excerpt = ""
    for csel in adapter.confirmation_selectors:
        try:
            el = page.locator(csel).first
            if el.is_visible(timeout=400):
                txt = (el.inner_text() or "").strip()
                if txt:
                    conf_excerpt = txt[:300]
                    break
        except Exception:
            pass

    conf_phrases = [
        "application submitted",
        "thank you for applying",
        "thanks for applying",
        "we have received your application",
        "application received",
        "successfully submitted",
        "your application has been submitted",
    ]
    phrase_hit = any(p in body_low for p in conf_phrases)
    url_hit = any(k in final_url.lower() for k in ["thank", "confirm", "submitted", "success=true", "complete"]) and final_url != initial_url

    ref_m = re.search(r"(?:confirmation|reference|application)\s*(?:id|number|code|#)\s*[:\-]?\s*([A-Z0-9\-]{4,32})", body_text, re.I)
    ref_id = ref_m.group(1) if ref_m else ""

    if conf_excerpt or phrase_hit or url_hit:
        return "submitted", ref_id, {
            "final_url": final_url,
            "confirmation_excerpt": conf_excerpt or body_text[:280],
            "url_changed": final_url != initial_url,
            "evidence_strength": "strong",
        }

    return "submission_uncertain", "", {
        "final_url": final_url,
        "page_excerpt": body_text[:280],
        "evidence_strength": "ambiguous",
    }


def _run_playwright_flow(
    user,
    job,
    application,
    resume_path: str,
    supplied_answers: dict[str, str],
    auto_submit: bool,
    preview_only: bool = False,
) -> AutomationResult:
    adapter = select_adapter(job)
    app_id = str(application.id)
    init_live_state(app_id, job.apply_url)
    logs: list[dict[str, Any]] = []

    def add_log(step: str, msg: str, level: str = "info", details: dict | None = None):
        logs.append({"step": step, "message": msg, "level": level, "details": details or {}})

    def _capture(page, step: str, msg: str, pct: int, status_override: str | None = None, *, stage: str | None = None, force: bool = False):
        img_bytes = None
        cur_url = job.apply_url
        cur_title = ""
        if page is not None:
            try:
                cur_url = page.url or job.apply_url
            except Exception:
                pass
            try:
                cur_title = page.title() or ""
            except Exception:
                pass
            try:
                img_bytes = page.screenshot(type="jpeg", quality=55, full_page=False, timeout=5000)
            except Exception:
                pass
        update_live_state(
            app_id,
            step=step,
            stage=stage or step,
            action_message=msg,
            current_url=cur_url,
            page_title=cur_title,
            progress_pct=pct,
            status=status_override,
            screenshot_bytes=img_bytes,
            min_frame_interval_s=0.6,
            force_frame=force,
        )

    add_log("adapter_selected", f"Selected {adapter.name} for {job.apply_url}")
    update_live_state(app_id, step="adapter_selected", action_message=f"Selected {adapter.name}", progress_pct=10)

    # Check if user has an authenticated BrowserSessionReference for this domain
    domain = urlparse(job.apply_url).netloc.lower()
    session_ref = BrowserSessionReference.objects.filter(user=user, domain=domain).first()
    storage_state = (
        session_ref.storage_state_path
        if session_ref and session_ref.storage_state_path and Path(session_ref.storage_state_path).exists()
        else None
    )

    # Pre-build handoff snapshot and isolate ORM lookups outside Playwright's event loop
    handoff_snapshot = _build_handoff_payload(user, job, resume_path, adapter)
    used_memory_ids: list[str] = []

    def _run_orm(fn, *args, **kwargs):
        with ThreadPoolExecutor(max_workers=1) as db_pool:
            return db_pool.submit(fn, *args, **kwargs).result()

    # If portal is strictly handoff-only and user hasn't linked an authenticated session, provide graceful handoff
    if adapter.is_handoff_only and not storage_state:
        add_log("manual_handoff", adapter.notes, level="warning")
        update_live_state(
            app_id,
            step="manual_handoff",
            action_message=f"{adapter.name}: Prepared resume & answers for manual handoff.",
            progress_pct=100,
            status="ready_to_apply",
        )
        return AutomationResult(
            outcome="manual_handoff",
            adapter_code=adapter.code,
            pause_reason="portal_requires_manual_handoff",
            handoff_payload=handoff_snapshot,
            logs=logs,
        )

    timeout_ms = getattr(settings, "PLAYWRIGHT_TIMEOUT_MS", 25000)

    def _finalize(res: AutomationResult) -> AutomationResult:
        if used_memory_ids:
            def _save_usage():
                from django.db import close_old_connections
                close_old_connections()
                try:
                    for mid in used_memory_ids:
                        try:
                            record_memory_usage(mid, application)
                        except Exception as exc:
                            logger.warning("Could not record memory usage %s: %s", mid, exc)
                finally:
                    close_old_connections()
            _run_orm(_save_usage)
        return res

    try:
        env_info = get_browser_environment()
        if not env_info["playwright_chromium_installed"] and not env_info["chrome_available"]:
            err_msg = env_info["missing_browser_message"]
            add_log("browser_missing", err_msg, level="error")
            update_live_state(app_id, step="browser_missing", stage="failed", action_message=err_msg, progress_pct=100, status="application_failed")
            return _finalize(AutomationResult(
                outcome="failed",
                adapter_code=adapter.code,
                error_message=err_msg,
                handoff_payload=handoff_snapshot,
                logs=logs,
            ))

        with sync_playwright() as p:
            update_live_state(app_id, step="browser_ready", stage="initializing_browser", action_message="Starting Chromium browser...", progress_pct=12)
            launch_kwargs: dict[str, Any] = {
                "headless": getattr(settings, "PLAYWRIGHT_HEADLESS", True),
                "args": ["--disable-dev-shm-usage"],
            }
            if not env_info["playwright_chromium_installed"] and env_info["system_chrome_path"]:
                launch_kwargs["executable_path"] = env_info["system_chrome_path"]
            browser = p.chromium.launch(**launch_kwargs)
            update_live_state(app_id, step="browser_ready", stage="browser_ready", action_message="Chromium browser ready.", progress_pct=15)
            context_kwargs: dict[str, Any] = {"viewport": {"width": 1024, "height": 640}}
            if storage_state:
                context_kwargs["storage_state"] = storage_state
                add_log("session_loaded", f"Loaded authenticated browser session for {domain}")

            context = browser.new_context(**context_kwargs)
            page = context.new_page()
            page.set_default_timeout(timeout_ms)

            add_log("navigate", f"Opening application page: {job.apply_url}")
            update_live_state(app_id, step="navigate", stage="opening_application", action_message=f"Opening {domain}...", current_url=job.apply_url, progress_pct=18)
            resp = None
            try:
                resp = page.goto(job.apply_url, wait_until="domcontentloaded", timeout=max(timeout_ms, 45000))
            except Exception as nav_exc:
                add_log("navigate_retry", f"Slow load ({nav_exc}); retrying with commit wait...", level="warning")
                update_live_state(app_id, step="navigate_retry", stage="opening_application", action_message=f"Slow connection on {domain} — retrying...", current_url=job.apply_url, progress_pct=22)
                resp = page.goto(job.apply_url, wait_until="commit", timeout=45000)
                page.wait_for_timeout(1200)
            _capture(page, "page_loaded", f"Loaded {domain} — inspecting form...", 28, stage="page_loaded", force=True)
            if resp and resp.status in {404, 410}:
                _capture(page, "expired", f"Page returned HTTP {resp.status} (expired).", 100, status_override="application_failed", stage="failed", force=True)
                browser.close()
                return AutomationResult(
                    outcome="failed",
                    adapter_code=adapter.code,
                    error_message=f"Application page returned HTTP {resp.status} (expired/not found).",
                    logs=logs,
                )

            try:
                page.wait_for_selector("input, textarea, select, button", timeout=3000)
            except Exception:
                pass

            gated, gate_reason = _detect_security_gate(page)
            if gated:
                add_log("security_gate", gate_reason, level="warning")
                _capture(page, "security_gate", gate_reason, 100, status_override="ready_to_apply", stage="manual_intervention_required", force=True)
                handoff = handoff_snapshot
                browser.close()
                return _finalize(AutomationResult(
                    outcome="manual_handoff",
                    adapter_code=adapter.code,
                    pause_reason="captcha_or_login_required",
                    error_message=gate_reason,
                    handoff_payload=handoff,
                    logs=logs,
                ))

            filled_answers: list[dict[str, Any]] = []
            max_steps = 5

            for step_idx in range(1, max_steps + 1):
                gated, gate_reason = _detect_security_gate(page)
                if gated:
                    add_log("security_gate", gate_reason, level="warning")
                    _capture(page, "security_gate", gate_reason, 100, status_override="ready_to_apply", stage="manual_intervention_required", force=True)
                    handoff = handoff_snapshot
                    browser.close()
                    return _finalize(AutomationResult(
                        outcome="manual_handoff",
                        adapter_code=adapter.code,
                        pause_reason="captcha_or_login_required",
                        error_message=gate_reason,
                        handoff_payload=handoff,
                        filled_answers=filled_answers,
                        logs=logs,
                    ))

                fields = page.evaluate(INSPECT_FIELDS_JS)
                add_log("form_detected", f"Step {step_idx}: detected {len(fields)} form fields.")
                update_live_state(app_id, step="form_detected", stage="detecting_form", action_message=f"Step {step_idx}: detected {len(fields)} form field(s).", progress_pct=min(70, 35 + step_idx * 8))

                for f_seed in fields:
                    seed_lbl, _ = sanitize_untrusted_text(f_seed.get("label") or f_seed.get("field_key") or "", max_length=160)
                    upsert_field_status(
                        app_id,
                        field_key=f_seed.get("field_key", ""),
                        label=seed_lbl,
                        field_type=f_seed.get("field_type", "text"),
                        actual_value=mask_preview_value(seed_lbl, str(f_seed.get("current_value") or "")),
                        status="pending",
                        required=bool(f_seed.get("required")),
                    )

                if not fields and step_idx == 1:
                    # Maybe there's an initial "Apply for this job" button to reveal the form
                    reveal_btn = _find_visible_button(page, [
                        "button:has-text('Apply for this job')",
                        "a:has-text('Apply for this job')",
                        "button:has-text('Apply Now')",
                        "button:has-text('Easy Apply')",
                    ])
                    if reveal_btn:
                        _capture(page, "click_apply", "Clicking Apply button to open form...", 38)
                        reveal_btn.click()
                        page.wait_for_timeout(800)
                        fields = page.evaluate(INSPECT_FIELDS_JS)
                        _capture(page, "form_detected", f"Opened form — {len(fields)} field(s) found.", 45)

                if not fields and step_idx == 1:
                    handoff = handoff_snapshot
                    browser.close()
                    return _finalize(AutomationResult(
                        outcome="manual_handoff",
                        adapter_code=adapter.code,
                        pause_reason="no_standard_form_detected",
                        error_message="No fillable HTML form detected; use prepared manual handoff.",
                        handoff_payload=handoff,
                        logs=logs,
                    ))

                missing_on_step: list[dict[str, Any]] = []

                for f in fields:
                    raw_label = f.get("label") or f.get("field_key")
                    clean_label, _ = sanitize_untrusted_text(raw_label, max_length=300)
                    f_key = f.get("field_key", "")
                    f_type = f.get("field_type", "text")
                    selector = f.get("selector", "")
                    options = f.get("options") or []
                    required = bool(f.get("required"))

                    # Handle file uploads (resume)
                    if f_type == "file":
                        if resume_path and Path(resume_path).exists():
                            expected_name = Path(resume_path).name
                            update_live_state(app_id, stage="uploading_resume", action_message=f"Uploading {expected_name}...")
                            upsert_field_status(app_id, field_key=f_key, label=clean_label or "Resume Upload", field_type="file", expected_value=expected_name, status="filling", source="resume_file", required=required)
                            try:
                                page.locator(selector).first.set_input_files(resume_path)
                                actual_file = page.evaluate("([sel, ft]) => (" + READ_ACTUAL_VALUE_JS + ")(sel, ft)", [selector, "file"])
                                ok_file, st_file, rsn_file = verify_field_value(expected_name, actual_file, "file")
                                upsert_field_status(app_id, field_key=f_key, label=clean_label or "Resume Upload", field_type="file", expected_value=expected_name, actual_value=str(actual_file or ""), status=st_file, reason=rsn_file, source="resume_file", required=required, log_event=True)
                                if ok_file:
                                    filled_answers.append({
                                        "field_key": f_key,
                                        "question_text": clean_label or "Resume Upload",
                                        "answer_text": expected_name,
                                        "field_type": "file",
                                        "source": "resume_file",
                                    })
                                    add_log("file_uploaded", f"Uploaded and verified resume {expected_name}")
                                elif required:
                                    missing_on_step.append({
                                        "field_key": f_key,
                                        "question": clean_label or "Resume file upload",
                                        "field_type": "file",
                                        "required": True,
                                        "options": [],
                                        "category": "other",
                                        "is_sensitive": False,
                                    })
                            except Exception as file_exc:
                                upsert_field_status(app_id, field_key=f_key, label=clean_label or "Resume Upload", field_type="file", expected_value=expected_name, status="failed", reason=str(file_exc)[:180], source="resume_file", required=required, log_event=True)
                                if required:
                                    missing_on_step.append({
                                        "field_key": f_key,
                                        "question": clean_label or "Resume file upload",
                                        "field_type": "file",
                                        "required": True,
                                        "options": [],
                                        "category": "other",
                                        "is_sensitive": False,
                                    })
                        elif required:
                            upsert_field_status(app_id, field_key=f_key, label=clean_label or "Resume Upload", field_type="file", status="manual_input_required", reason="No resume uploaded.", required=True, log_event=True)
                            missing_on_step.append({
                                "field_key": f_key,
                                "question": clean_label or "Resume file upload",
                                "field_type": "file",
                                "required": True,
                                "options": [],
                                "category": "other",
                                "is_sensitive": False,
                            })
                        else:
                            upsert_field_status(app_id, field_key=f_key, label=clean_label or "Resume Upload", field_type="file", status="skipped", reason="Optional and no file provided.")
                        continue

                    # Check user-supplied answers for this specific application first
                    supplied_val = supplied_answers.get(f_key) or supplied_answers.get(clean_label)
                    if supplied_val is not None and str(supplied_val).strip() != "":
                        resolved = {
                            "status": "resolved",
                            "answer": str(supplied_val),
                            "source": "application_supplied",
                            "memory_id": None,
                        }
                    else:
                        def _resolve_in_thread():
                            from django.db import close_old_connections
                            close_old_connections()
                            try:
                                return resolve_question_answer(user, clean_label, options=options)
                            finally:
                                close_old_connections()
                        resolved = _run_orm(_resolve_in_thread)

                    if resolved["status"] == "resolved":
                        val = str(resolved["answer"])
                        masked_exp = mask_preview_value(clean_label, val)
                        src_name = resolved.get("source", "candidate_profile")
                        try:
                            cur_val = page.evaluate("([sel, ft]) => (" + READ_ACTUAL_VALUE_JS + ")(sel, ft)", [selector, f_type])
                            already_ok, _, _ = verify_field_value(val, cur_val, f_type)
                            if already_ok:
                                upsert_field_status(app_id, field_key=f_key, label=clean_label, field_type=f_type, expected_value=masked_exp, actual_value=mask_preview_value(clean_label, str(cur_val or "")), status="verified", reason="Already matched in browser.", source=src_name, required=required)
                                filled_answers.append({
                                    "field_key": f_key,
                                    "question_text": clean_label,
                                    "answer_text": val,
                                    "field_type": f_type,
                                    "source": src_name,
                                    "memory_id": resolved.get("memory_id"),
                                })
                                continue

                            update_live_state(app_id, stage="filling_information", action_message=f"Filling {clean_label}...")
                            upsert_field_status(app_id, field_key=f_key, label=clean_label, field_type=f_type, expected_value=masked_exp, status="filling", source=src_name, required=required)

                            if f_type == "select":
                                try:
                                    page.locator(selector).first.select_option(label=val)
                                except Exception:
                                    page.locator(selector).first.select_option(value=val)
                            elif f_type == "radio":
                                radios = page.locator(selector)
                                matched_radio = False
                                for r_i in range(radios.count()):
                                    r_el = radios.nth(r_i)
                                    r_val = (r_el.get_attribute("value") or "").strip()
                                    r_id = r_el.get_attribute("id") or ""
                                    lbl_txt = ""
                                    if r_id:
                                        lbl_loc = page.locator(f"label[for='{r_id}']")
                                        if lbl_loc.count():
                                            lbl_txt = lbl_loc.first.inner_text().strip()
                                    if val.lower() in {r_val.lower(), lbl_txt.lower()} or val.lower() in lbl_txt.lower():
                                        r_el.check()
                                        matched_radio = True
                                        break
                                if not matched_radio:
                                    raise ValueError(f"No matching radio option for '{val}'")
                            elif f_type == "checkbox":
                                chk = page.locator(selector).first
                                truthy = val.lower() in {"yes", "true", "1", "agree", "checked", "i agree"}
                                if truthy and not chk.is_checked():
                                    chk.check()
                                elif not truthy and chk.is_checked():
                                    chk.uncheck()
                            else:
                                loc = page.locator(selector).first
                                loc.fill(val)
                                chk_val = page.evaluate("([sel, ft]) => (" + READ_ACTUAL_VALUE_JS + ")(sel, ft)", [selector, f_type])
                                ok_pre, _, _ = verify_field_value(val, chk_val, f_type)
                                if not ok_pre:
                                    page.evaluate("([sel, v]) => (" + SET_REACT_VALUE_JS + ")(sel, v)", [selector, val])

                            update_live_state(app_id, stage="verifying_information", action_message=f"Verifying {clean_label}...")
                            actual_dom = page.evaluate("([sel, ft]) => (" + READ_ACTUAL_VALUE_JS + ")(sel, ft)", [selector, f_type])
                            ok_ver, st_ver, rsn_ver = verify_field_value(val, actual_dom, f_type)
                            upsert_field_status(
                                app_id,
                                field_key=f_key,
                                label=clean_label,
                                field_type=f_type,
                                expected_value=masked_exp,
                                actual_value=mask_preview_value(clean_label, str(actual_dom if actual_dom is not None else "")),
                                status=st_ver,
                                reason=rsn_ver,
                                source=src_name,
                                required=required,
                                log_event=True,
                            )

                            if ok_ver:
                                filled_answers.append({
                                    "field_key": f_key,
                                    "question_text": clean_label,
                                    "answer_text": val,
                                    "field_type": f_type,
                                    "source": src_name,
                                    "memory_id": resolved.get("memory_id"),
                                })
                                if resolved.get("memory_id"):
                                    used_memory_ids.append(resolved["memory_id"])
                            elif required:
                                missing_on_step.append({
                                    "field_key": f_key,
                                    "question": clean_label,
                                    "field_type": f_type,
                                    "required": True,
                                    "options": options,
                                    "category": resolved.get("category", "other"),
                                    "is_sensitive": resolved.get("is_sensitive", False),
                                    "suggested_answer": val,
                                })
                        except Exception as exc:
                            add_log("fill_warning", f"Could not fill {f_key}: {exc}", level="warning")
                            upsert_field_status(app_id, field_key=f_key, label=clean_label, field_type=f_type, expected_value=masked_exp, status="failed", reason=str(exc)[:180], source=src_name, required=required, log_event=True)
                            if required:
                                missing_on_step.append({
                                    "field_key": f_key,
                                    "question": clean_label,
                                    "field_type": f_type,
                                    "required": True,
                                    "options": options,
                                    "category": resolved.get("category", "other"),
                                    "is_sensitive": resolved.get("is_sensitive", False),
                                })

                    elif resolved["status"] in {"missing", "needs_confirmation"}:
                        if required or f_type in {"select", "radio", "textarea"} or any(
                            kw in clean_label.lower()
                            for kw in ["salary", "ctc", "notice", "relocate", "authorized", "visa", "sponsor", "experience", "availability"]
                        ):
                            upsert_field_status(app_id, field_key=f_key, label=clean_label, field_type=f_type, status="manual_input_required", reason="Candidate answer required." if resolved["status"] == "missing" else "Requires explicit confirmation.", required=required, log_event=True)
                            missing_on_step.append({
                                "field_key": f_key,
                                "question": clean_label,
                                "field_type": f_type,
                                "required": required,
                                "options": options,
                                "category": resolved.get("category", "other"),
                                "is_sensitive": resolved.get("is_sensitive", False),
                                "suggested_answer": resolved.get("suggested_answer"),
                            })
                        else:
                            upsert_field_status(app_id, field_key=f_key, label=clean_label, field_type=f_type, status="skipped", reason="Optional field with no saved answer.")

                if missing_on_step:
                    add_log(
                        "paused_missing_info",
                        f"Paused at step {step_idx}: {len(missing_on_step)} question(s) need candidate input.",
                        details={"questions": [q["question"] for q in missing_on_step]},
                    )
                    _capture(page, "waiting_for_info", f"Paused at step {step_idx} — waiting for {len(missing_on_step)} answer(s).", 75, status_override="waiting_for_info", stage="awaiting_manual_input", force=True)
                    browser.close()
                    return _finalize(AutomationResult(
                        outcome="waiting_for_info",
                        adapter_code=adapter.code,
                        pause_reason="missing_candidate_information",
                        missing_questions=missing_on_step,
                        filled_answers=filled_answers,
                        workflow_state={"paused_at_step": step_idx, "url": page.url},
                        logs=logs,
                    ))

                # Check for Next button (multi-step form) before Submit
                next_btn = _find_visible_button(page, adapter.next_button_selectors)
                submit_btn = _find_visible_button(page, adapter.apply_button_selectors)

                if next_btn and (not submit_btn or next_btn.inner_text().strip().lower() not in {"submit", "submit application"}):
                    add_log("advance_step", f"Advancing from step {step_idx} to next step.")
                    _capture(page, "advance_step", f"Filled step {step_idx} — moving to next step...", min(82, 50 + step_idx * 12))
                    next_btn.click()
                    page.wait_for_timeout(700)
                    continue

                if not adapter.supports_automated_submit:
                    add_log("handoff_before_submit", adapter.notes, level="warning")
                    _capture(page, "handoff_before_submit", "Form filled — paused before manual submit per site rules.", 95, status_override="ready_to_apply")
                    handoff = handoff_snapshot
                    browser.close()
                    return _finalize(AutomationResult(
                        outcome="manual_handoff",
                        adapter_code=adapter.code,
                        pause_reason="adapter_requires_manual_submit",
                        filled_answers=filled_answers,
                        handoff_payload=handoff,
                        logs=logs,
                    ))

                if preview_only or not auto_submit:
                    msg = f"Preview ready ({len(filled_answers)} verified fields) — review and click Submit Application."
                    add_log("preview_ready", msg)
                    _capture(page, "ready_to_review", msg, 92, status_override="ready_to_review", stage="awaiting_review", force=True)
                    handoff = handoff_snapshot
                    browser.close()
                    return _finalize(AutomationResult(
                        outcome="ready_to_review",
                        adapter_code=adapter.code,
                        pause_reason="preview_awaiting_final_submit",
                        filled_answers=filled_answers,
                        handoff_payload=handoff,
                        workflow_state={"url": page.url, "engine": "playwright", "preview_ready": True},
                        logs=logs,
                    ))

                if submit_btn:
                    initial_url = page.url
                    add_log("submitting", "All required fields verified; clicking Submit.")
                    _capture(page, "submitting", "All fields filled — submitting application...", 90)
                    submit_btn.click()
                    status_str, ref_id, evidence = _verify_submission_result(page, initial_url, adapter)
                    add_log("verification", f"Submission verification result: {status_str}", details=evidence)
                    _capture(page, "verification", f"Submission status: {status_str.replace('_', ' ')}", 100, status_override=status_str, stage="completed" if status_str == "submitted" else "manual_intervention_required", force=True)
                    browser.close()
                    return _finalize(AutomationResult(
                        outcome=status_str,
                        adapter_code=adapter.code,
                        confirmation_reference=ref_id,
                        submission_evidence=evidence,
                        filled_answers=filled_answers,
                        error_message=evidence.get("validation_error", "") if status_str == "failed" else "",
                        logs=logs,
                    ))

                # Neither Next nor Submit found after filling
                handoff = handoff_snapshot
                browser.close()
                return _finalize(AutomationResult(
                    outcome="manual_handoff",
                    adapter_code=adapter.code,
                    pause_reason="submit_button_not_found",
                    filled_answers=filled_answers,
                    handoff_payload=handoff,
                    logs=logs,
                ))

            browser.close()
            return _finalize(AutomationResult(
                outcome="manual_handoff",
                adapter_code=adapter.code,
                pause_reason="max_steps_exceeded",
                filled_answers=filled_answers,
                handoff_payload=handoff_snapshot,
                logs=logs,
            ))

    except Exception as exc:
        logger.exception("Playwright automation error for %s: %s", job.apply_url, exc)
        add_log("exception", str(exc), level="error")
        update_live_state(app_id, step="error", action_message=str(exc)[:240], progress_pct=100, status="application_failed")
        return _finalize(AutomationResult(
            outcome="failed",
            adapter_code=adapter.code,
            error_message=str(exc),
            handoff_payload=handoff_snapshot,
            logs=logs,
        ))


def execute_application_automation(
    user,
    job,
    application,
    resume_path: str,
    supplied_answers: dict[str, str],
    auto_submit: bool = True,
    preview_only: bool = False,
) -> AutomationResult:
    """
    Thread-safe wrapper around Playwright Sync API so it executes cleanly whether called
    from Django WSGI views, Celery workers, or asyncio-enabled test runners.
    """
    try:
        asyncio.get_running_loop()
        in_async = True
    except RuntimeError:
        in_async = False

    if in_async:
        with ThreadPoolExecutor(max_workers=1) as pool:
            fut = pool.submit(
                _run_playwright_flow,
                user,
                job,
                application,
                resume_path,
                supplied_answers,
                auto_submit,
                preview_only,
            )
            return fut.result()

    return _run_playwright_flow(user, job, application, resume_path, supplied_answers, auto_submit, preview_only)
