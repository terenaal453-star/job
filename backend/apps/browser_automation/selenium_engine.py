"""
Selenium WebDriver automation engine for JobPilot.
Supports:
1. User-owned persistent browser profiles (user signs in manually; zero plaintext passwords stored).
2. Form inspection, auto-fill, resume upload, live JPEG preview screenshots, Preview-before-Submit,
   and verified final Submission.
3. Rendered-DOM job discovery on public JS-heavy company career pages and user-authenticated
   portal sessions (strictly stops on CAPTCHA/OTP/login walls; never bypasses security controls).
"""
from __future__ import annotations

import io
import json
import logging
import os
import re
import subprocess
import time
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse

from django.conf import settings
from PIL import Image

from django.db.models import Q

from apps.candidate_memory.services import record_memory_usage, resolve_question_answer
from core.security import sanitize_untrusted_text
from .adapters import select_adapter
from .browser_manager import (
    find_firefox_binary,
    find_preferred_chromium,
    get_browser_environment,
    get_user_profile_dir,
    is_profile_locked,
    launch_visible_browser,
)
from .engine import AutomationResult, INSPECT_FIELDS_JS, _build_handoff_payload
from .field_verifier import (
    READ_ACTUAL_VALUE_JS,
    SET_REACT_VALUE_JS,
    mask_preview_value,
    verify_field_value,
)
from .live_preview import init_live_state, update_live_state, upsert_field_status

logger = logging.getLogger(__name__)


def _user_profile_dir(user, portal_key: str) -> Path:
    return get_user_profile_dir("selenium", str(user.id), portal_key)


def _png_to_jpeg(png_bytes: bytes, quality: int = 58) -> bytes:
    try:
        im = Image.open(io.BytesIO(png_bytes)).convert("RGB")
        im.thumbnail((1024, 680))
        buf = io.BytesIO()
        im.save(buf, format="JPEG", quality=quality)
        return buf.getvalue()
    except Exception:
        return b""


def _find_chrome_binary() -> str | None:
    """Locate system Chrome/Chromium or Playwright-managed Chromium cross-platform."""
    return find_preferred_chromium()


def create_selenium_driver(headless: bool = True, profile_dir: Path | None = None):
    """
    Create a Selenium WebDriver using Chrome/Chromium (preferred) or Firefox ESR fallback.
    Selenium Manager resolves matching drivers automatically.
    """
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options as ChromeOptions
    from selenium.webdriver.firefox.options import Options as FirefoxOptions

    chrome_bin = _find_chrome_binary()
    if chrome_bin:
        opts = ChromeOptions()
        opts.binary_location = chrome_bin
        if headless:
            opts.add_argument("--headless=new")
        opts.add_argument("--no-sandbox")
        opts.add_argument("--disable-dev-shm-usage")
        opts.add_argument("--disable-gpu")
        opts.add_argument("--window-size=1024,680")
        if profile_dir:
            opts.add_argument(f"--user-data-dir={profile_dir}")
        driver = webdriver.Chrome(options=opts)
        driver.set_page_load_timeout(45)
        return driver

    # Fallback to Firefox ESR if installed
    ff_opts = FirefoxOptions()
    if headless:
        ff_opts.add_argument("-headless")
    if profile_dir:
        ff_opts.add_argument("-profile")
        ff_opts.add_argument(str(profile_dir))
    driver = webdriver.Firefox(options=ff_opts)
    driver.set_window_size(1024, 680)
    driver.set_page_load_timeout(45)
    return driver


def _detect_security_gate_selenium(driver) -> tuple[bool, str]:
    from selenium.webdriver.common.by import By

    captcha_css = [
        "iframe[src*='recaptcha']",
        "iframe[src*='hcaptcha']",
        "iframe[src*='challenges.cloudflare.com']",
        ".g-recaptcha",
        ".h-captcha",
        ".cf-turnstile",
        "[data-captcha='true']",
    ]
    for css in captcha_css:
        try:
            els = driver.find_elements(By.CSS_SELECTOR, css)
            if any(el.is_displayed() for el in els):
                return True, "CAPTCHA or anti-bot verification detected; complete manually."
        except Exception:
            pass

    try:
        body_low = (driver.execute_script("return (document.body && document.body.innerText) || '';") or "")[:6000].lower()
        if any(
            p in body_low
            for p in ["verify you are human", "complete the captcha", "i am not a robot", "enter the otp", "two-factor authentication"]
        ):
            return True, "Human verification / OTP / 2FA challenge detected on page."
    except Exception:
        pass

    try:
        pw_els = driver.find_elements(By.CSS_SELECTOR, "input[type='password']")
        file_els = driver.find_elements(By.CSS_SELECTOR, "input[type='file']")
        job_links = driver.find_elements(
            By.CSS_SELECTOR,
            "a[href*='/jobs/view/'], a[href*='/job-listings'], article.jobTuple, .job_seen_beacon, .individual_internship, [data-test='JobListing']",
        )
        # Only treat password field as a blocking wall when no job cards/resume input are visible
        if any(el.is_displayed() for el in pw_els) and not file_els and len(job_links) == 0:
            return True, "Login required. Click 'Login' to sign in manually with your own account, then click 'Scan' again."
    except Exception:
        pass

    return False, ""


def _portal_code_for_url(url: str, source_code: str = "") -> str:
    host = (urlparse(url).netloc or "").lower()
    for code in ["linkedin", "naukri", "wellfound", "indeed", "internshala", "instahyre", "cutshort", "foundit", "glassdoor", "hirist", "freshersworld", "apna"]:
        if code in host or source_code == code:
            return code
    if "workatastartup.com" in host or "ycombinator.com" in host or source_code == "ycombinator":
        return "ycombinator"
    if "google.com" in host and "careers" in (url or "").lower():
        return "google_careers"
    return (source_code or host or "company_careers")[:64]


def get_selenium_status(user) -> dict[str, Any]:
    """
    Report Selenium runtime readiness, built-in + user-added remembered portals
    from JobSource, and resume-driven search URLs derived from the candidate profile.
    """
    from urllib.parse import quote_plus
    from apps.candidates.models import CandidateProfile
    from apps.job_sources.models import JobSource
    from apps.job_sources.registry import ensure_job_sources

    ensure_job_sources()
    profile = CandidateProfile.objects.filter(user=user).first()
    prefs = getattr(user, "preferences", None)
    skills = list(profile.skills.values_list("canonical_name", flat=True)[:3]) if profile else []
    query_terms = " ".join(skills[:2] + ["software engineer"]) if skills else "software engineer fresher"
    query_terms = " ".join(query_terms.split())
    location_term = (
        (profile.location.split(",")[0].strip() if profile and profile.location else "")
        or (prefs.primary_location if prefs and prefs.primary_location else "India")
    )
    q = quote_plus(query_terms)
    q_slug = "-".join(re.sub(r"[^a-z0-9\s]+", " ", query_terms.lower()).split()[:4]) or "software-engineer"
    loc_q = quote_plus(location_term)
    loc_slug = "-".join(re.sub(r"[^a-z0-9\s]+", " ", location_term.lower()).split()[:2]) or "india"

    built_in_urls = {
        "linkedin": f"https://www.linkedin.com/jobs/search/?keywords={q}&location={loc_q}&f_E=1%2C2",
        "naukri": f"https://www.naukri.com/{q_slug}-jobs-in-{loc_slug}",
        "wellfound": "https://wellfound.com/jobs",
        "indeed": f"https://in.indeed.com/jobs?q={q}&l={loc_q}",
        "internshala": f"https://internshala.com/jobs/{q_slug}-jobs/",
        "instahyre": "https://www.instahyre.com/search-jobs/",
        "ycombinator": f"https://www.workatastartup.com/jobs?query={q}",
        "cutshort": "https://cutshort.io/jobs",
        "hirist": f"https://www.hirist.tech/k/{q_slug}-jobs",
        "foundit": f"https://www.foundit.in/srp/results?query={q}&locations={loc_q}",
        "glassdoor": f"https://www.glassdoor.co.in/Job/jobs.htm?sc.keyword={q}",
        "freshersworld": f"https://www.freshersworld.com/jobs/jobsearch/{q_slug}-jobs",
        "apna": "https://apna.co/jobs",
    }

    env_info = get_browser_environment()
    chrome_bin = env_info["chrome_binary"] or None
    ff_bin = bool(find_firefox_binary())
    display_ok = env_info["display_available"]

    seen_codes: set[str] = set()
    items = []

    def _has_profile_data(code: str) -> bool:
        pdir = get_user_profile_dir("selenium", str(user.id), code)
        try:
            return any(pdir.iterdir())
        except Exception:
            return False

    core_list = [
        ("linkedin", "LinkedIn Jobs"),
        ("naukri", "Naukri.com"),
        ("wellfound", "Wellfound"),
        ("indeed", "Indeed India"),
        ("internshala", "Internshala"),
        ("instahyre", "Instahyre"),
        ("ycombinator", "Y Combinator"),
    ]
    for code, name in core_list:
        seen_codes.add(code)
        items.append({
            "id": "",
            "code": code,
            "name": name,
            "default_url": built_in_urls[code],
            "has_profile": _has_profile_data(code),
            "requires_login": True,
            "is_custom": False,
        })

    custom_sources = JobSource.objects.filter(
        Q(owner__isnull=True) | Q(owner=user),
        category="portal_assisted",
        is_enabled=True,
    ).order_by("name")
    for src in custom_sources:
        if src.code in seen_codes:
            continue
        url = built_in_urls.get(src.code) or src.official_docs_url
        if not url:
            continue
        is_custom = src.known_limitations.startswith("Custom user-added portal")
        if not is_custom and src.code not in {"cutshort", "hirist", "foundit", "glassdoor", "freshersworld"}:
            continue
        seen_codes.add(src.code)
        items.append({
            "id": str(src.id),
            "code": src.code,
            "name": src.name,
            "default_url": url,
            "has_profile": _has_profile_data(src.code),
            "requires_login": bool(src.auth_required),
            "is_custom": is_custom,
        })

    return {
        "os": env_info["os"],
        "is_windows": env_info["is_windows"],
        "chrome_available": bool(chrome_bin),
        "chrome_binary": chrome_bin or "",
        "system_chrome_path": env_info["system_chrome_path"],
        "playwright_chromium_installed": env_info["playwright_chromium_installed"],
        "playwright_chromium_path": env_info["playwright_chromium_path"],
        "firefox_available": ff_bin,
        "display_available": display_ok,
        "install_command": env_info["install_command"],
        "missing_browser_message": env_info["missing_browser_message"],
        "resume_query": query_terms,
        "resume_location": location_term,
        "resume_skills": skills,
        "portals": items,
    }


def _extract_portal_cards(soup, base_url: str, portal_code: str, host: str) -> list[dict[str, str]]:
    """
    Portal-specific DOM extractors for rendered job search pages accessed via the
    user's own browser profile (LinkedIn, Naukri, Wellfound, Indeed, Internshala,
    Instahyre, Y Combinator).
    """
    items: list[dict[str, str]] = []
    seen: set[str] = set()

    def _add(title: str, company: str, location: str, apply_url: str, desc: str = ""):
        t = " ".join((title or "").split())[:240]
        u = urljoin(base_url, (apply_url or "").strip())
        if not t or len(t) < 4 or not u.startswith(("http://", "https://")) or u in seen:
            return
        seen.add(u)
        items.append({
            "title": t,
            "company": (" ".join((company or "").split()) or host.replace("www.", "").split(".")[0].title())[:180],
            "location": (" ".join((location or "").split()) or "India / Remote")[:180],
            "description": desc or f"Discovered via Selenium ({portal_code}) from {base_url}",
            "apply_url": u,
        })

    if portal_code == "linkedin":
        for card in soup.select(".job-card-container, .base-card, li[data-occludable-job-id]"):
            a = card.select_one("a[href*='/jobs/view/'], a.base-card__full-link, a.job-card-list__title")
            if not a or not a.get("href"):
                continue
            comp_el = card.select_one(".job-card-container__primary-description, .base-search-card__subtitle, .artdeco-entity-lockup__subtitle")
            loc_el = card.select_one(".job-card-container__metadata-item, .job-search-card__location, .artdeco-entity-lockup__caption")
            _add(a.get_text(" ", strip=True), comp_el.get_text(" ", strip=True) if comp_el else "", loc_el.get_text(" ", strip=True) if loc_el else "", a["href"])

    elif portal_code == "naukri":
        for card in soup.select("article.jobTuple, .srp-jobtuple-wrapper, .cust-job-tuple"):
            a = card.select_one("a.title, a[href*='job-listings']")
            if not a or not a.get("href"):
                continue
            comp_el = card.select_one("a.comp-name, a.subTitle, .comp-name")
            loc_el = card.select_one(".locWdth, .loc span, .location")
            desc_el = card.select_one(".job-desc, .row3")
            _add(
                a.get_text(" ", strip=True),
                comp_el.get_text(" ", strip=True) if comp_el else "",
                loc_el.get_text(" ", strip=True) if loc_el else "",
                a["href"],
                desc_el.get_text(" ", strip=True) if desc_el else "",
            )

    elif portal_code == "indeed":
        for card in soup.select(".job_seen_beacon, .resultContent"):
            a = card.select_one("a.jcs-JobTitle, h2.jobTitle a, a[href*='/rc/clk'], a[href*='viewjob']")
            if not a or not a.get("href"):
                continue
            comp_el = card.select_one("[data-testid='company-name'], .companyName")
            loc_el = card.select_one("[data-testid='text-location'], .companyLocation")
            desc_el = card.select_one(".job-snippet, .underShelfFooter")
            _add(
                a.get_text(" ", strip=True),
                comp_el.get_text(" ", strip=True) if comp_el else "",
                loc_el.get_text(" ", strip=True) if loc_el else "",
                a["href"],
                desc_el.get_text(" ", strip=True) if desc_el else "",
            )

    elif portal_code == "wellfound":
        for card in soup.select("[data-test='JobListing'], [data-test='StartupResult'], .styles_jobListing__"):
            a = card.select_one("a[href*='/jobs/']")
            if not a or not a.get("href"):
                continue
            comp_el = card.select_one("h2, [data-test='StartupLink'], a[href*='/company/']")
            loc_el = card.select_one("[data-test='location'], .styles_location__")
            _add(a.get_text(" ", strip=True), comp_el.get_text(" ", strip=True) if comp_el else "", loc_el.get_text(" ", strip=True) if loc_el else "", a["href"])

    elif portal_code == "internshala":
        for card in soup.select(".individual_internship, .internship_meta"):
            a = card.select_one("a.job-title-href, .job-internship-name a, .profile a, a[href*='/internship/detail/'], a[href*='/job/detail/']")
            if not a or not a.get("href"):
                continue
            comp_el = card.select_one(".company-name, .company_name, .heading_6")
            loc_el = card.select_one(".locations, #location_names")
            _add(a.get_text(" ", strip=True), comp_el.get_text(" ", strip=True) if comp_el else "", loc_el.get_text(" ", strip=True) if loc_el else "", a["href"])

    elif portal_code == "instahyre":
        for card in soup.select("[id^='job-card'], .employer-block, .opportunity-card"):
            a = card.select_one("a[href*='/job-'], a.employer-job-name")
            if not a or not a.get("href"):
                continue
            comp_el = card.select_one(".company-name, .employer-name")
            loc_el = card.select_one(".location, .job-location")
            _add(a.get_text(" ", strip=True), comp_el.get_text(" ", strip=True) if comp_el else "", loc_el.get_text(" ", strip=True) if loc_el else "", a["href"])

    elif portal_code == "ycombinator":
        for card in soup.select(".job-name, .company-job, li, div"):
            a = card.select_one("a[href*='/jobs/']")
            if not a or not a.get("href"):
                continue
            if card.name == "div" and len(card.select("a[href*='/jobs/']")) > 2:
                continue
            comp_el = card.select_one(".company-name, a[href*='/companies/']")
            _add(a.get_text(" ", strip=True), comp_el.get_text(" ", strip=True) if comp_el else "", "YC Startup", a["href"])
            if len(items) >= 40:
                break

    elif portal_code == "cutshort":
        for card in soup.select("a[href*='/job/'], [data-testid='job-card']"):
            href = card.get("href") or (card.select_one("a[href*='/job/']") or {}).get("href")
            if not href:
                continue
            title_el = card.select_one("h2, h3, .title") or card
            comp_el = card.select_one("a[href*='/company/'], .company-name")
            _add(title_el.get_text(" ", strip=True), comp_el.get_text(" ", strip=True) if comp_el else "", "India", href)
            if len(items) >= 40:
                break

    elif portal_code == "hirist":
        for card in soup.select(".joblist-card, .job-tuple, article"):
            a = card.select_one("a[href*='/j/'], a.job-title")
            if not a or not a.get("href"):
                continue
            comp_el = card.select_one(".company-name, .cmp-name")
            loc_el = card.select_one(".location, .loc")
            _add(a.get_text(" ", strip=True), comp_el.get_text(" ", strip=True) if comp_el else "", loc_el.get_text(" ", strip=True) if loc_el else "India", a["href"])

    elif portal_code == "foundit":
        for card in soup.select(".srpResultCardContainer, .card-apply-content"):
            a = card.select_one("a[href*='/job/'], .jobTitle a")
            if not a or not a.get("href"):
                continue
            comp_el = card.select_one(".companyName, .company-name")
            loc_el = card.select_one(".details .bodyRow, .loc")
            _add(a.get_text(" ", strip=True), comp_el.get_text(" ", strip=True) if comp_el else "", loc_el.get_text(" ", strip=True) if loc_el else "India", a["href"])

    elif "google" in portal_code or "careers.google" in host or ("google.com" in host and "careers" in base_url):
        for card in soup.select("li.lLd3Je, div[jsaction]"):
            a = card.select_one("a[href*='jobs/results/']")
            if not a or not a.get("href"):
                continue
            title_el = card.select_one("h3, .QJPWVe") or a
            loc_el = card.select_one(".r0wTof, .pwO9Dc")
            _add(title_el.get_text(" ", strip=True), "Google", loc_el.get_text(" ", strip=True) if loc_el else "India / Global", a["href"])
            if len(items) >= 40:
                break

    return items


def execute_selenium_application(
    user,
    job,
    application,
    resume_path: str,
    supplied_answers: dict[str, str],
    auto_submit: bool = True,
    preview_only: bool = False,
) -> AutomationResult:
    """
    Fill (and optionally submit) a job application using Selenium WebDriver.
    When preview_only=True, stops right BEFORE clicking Submit so the user can review
    every AI-filled field + live screenshot and then click the final Submit button.
    """
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support.ui import Select

    adapter = select_adapter(job)
    app_id = str(application.id)
    init_live_state(app_id, job.apply_url)
    logs: list[dict[str, Any]] = []
    used_memory_ids: list[str] = []
    handoff_snapshot = _build_handoff_payload(user, job, resume_path, adapter)
    domain = urlparse(job.apply_url).netloc.lower()
    profile_dir = _user_profile_dir(user, _portal_code_for_url(job.apply_url, adapter.code))

    def add_log(step: str, msg: str, level: str = "info", details: dict | None = None):
        logs.append({"step": step, "message": msg, "level": level, "details": details or {}})

    def _capture(driver, step: str, msg: str, pct: int, status_override: str | None = None, *, stage: str | None = None, force: bool = False):
        jpg = None
        cur_url = job.apply_url
        cur_title = ""
        if driver is not None:
            try:
                cur_url = driver.current_url or job.apply_url
            except Exception:
                pass
            try:
                cur_title = driver.title or ""
            except Exception:
                pass
            try:
                jpg = _png_to_jpeg(driver.get_screenshot_as_png())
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
            screenshot_bytes=jpg or None,
            min_frame_interval_s=0.6,
            force_frame=force,
        )

    locked, lock_msg = is_profile_locked(profile_dir, engine="selenium", user_id=str(user.id), portal_code=_portal_code_for_url(job.apply_url, adapter.code))
    if locked:
        add_log("profile_locked", lock_msg, level="warning")
        update_live_state(app_id, step="profile_locked", stage="manual_intervention_required", action_message=lock_msg, progress_pct=100, status="application_failed")
        return AutomationResult(
            outcome="failed",
            adapter_code=f"selenium:{adapter.code}",
            error_message=lock_msg,
            handoff_payload=handoff_snapshot,
            logs=logs,
        )

    add_log("engine_selected", f"Running Selenium WebDriver ({adapter.name}) — mode={'preview' if preview_only else 'submit'}.")
    update_live_state(app_id, step="engine_selected", stage="initializing_browser", action_message="Launching Selenium WebDriver...", progress_pct=10)

    driver = None
    try:
        from selenium.webdriver.support.ui import WebDriverWait
        from selenium.webdriver.support import expected_conditions as EC

        driver = create_selenium_driver(headless=getattr(settings, "PLAYWRIGHT_HEADLESS", True), profile_dir=profile_dir)
        update_live_state(app_id, step="navigate", stage="opening_application", action_message=f"Opening {domain} with Selenium...", current_url=job.apply_url, progress_pct=20)
        driver.get(job.apply_url)
        try:
            WebDriverWait(driver, 6).until(EC.presence_of_element_located((By.CSS_SELECTOR, "input, textarea, select, button")))
        except Exception:
            pass
        _capture(driver, "page_loaded", f"Loaded {domain} via Selenium — checking form...", 32, stage="page_loaded", force=True)

        gated, gate_reason = _detect_security_gate_selenium(driver)
        if gated:
            add_log("security_gate", gate_reason, level="warning")
            _capture(driver, "security_gate", gate_reason, 100, status_override="ready_to_apply")
            return AutomationResult(
                outcome="manual_handoff",
                adapter_code=f"selenium:{adapter.code}",
                pause_reason="captcha_or_login_required",
                error_message=gate_reason,
                handoff_payload=handoff_snapshot,
                logs=logs,
            )

        fields = driver.execute_script(f"return ({INSPECT_FIELDS_JS})();") or []
        add_log("form_detected", f"Selenium detected {len(fields)} form field(s).")
        update_live_state(app_id, step="form_detected", stage="detecting_form", action_message=f"Detected {len(fields)} form field(s).", progress_pct=42)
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

        if not fields:
            # Try clicking an Apply button to open the form
            for label_txt in ["Apply for this job", "Apply Now", "Easy Apply", "Apply"]:
                try:
                    btns = driver.find_elements(By.XPATH, f"//button[contains(., '{label_txt}')] | //a[contains(., '{label_txt}')]")
                    vis = next((b for b in btns if b.is_displayed()), None)
                    if vis:
                        vis.click()
                        time.sleep(1.5)
                        fields = driver.execute_script(f"return ({INSPECT_FIELDS_JS})();") or []
                        _capture(driver, "form_opened", f"Opened application form ({len(fields)} field(s)).", 50)
                        break
                except Exception:
                    continue

        if not fields:
            _capture(driver, "no_form", "No fillable HTML form detected; handoff ready.", 100, status_override="ready_to_apply")
            return AutomationResult(
                outcome="manual_handoff",
                adapter_code=f"selenium:{adapter.code}",
                pause_reason="no_standard_form_detected",
                error_message="No fillable HTML form detected on page; prepared answers are ready below.",
                handoff_payload=handoff_snapshot,
                logs=logs,
            )

        filled_answers: list[dict[str, Any]] = []
        missing_questions: list[dict[str, Any]] = []

        for f in fields:
            raw_label = f.get("label") or f.get("field_key") or ""
            clean_label, _ = sanitize_untrusted_text(raw_label, max_length=300)
            f_key = f.get("field_key", "")
            f_type = f.get("field_type", "text")
            selector = f.get("selector", "")
            options = f.get("options") or []
            required = bool(f.get("required"))

            if f_type == "file":
                if resume_path and Path(resume_path).exists():
                    expected_name = Path(resume_path).name
                    update_live_state(app_id, stage="uploading_resume", action_message=f"Uploading {expected_name}...")
                    upsert_field_status(app_id, field_key=f_key, label=clean_label or "Resume Upload", field_type="file", expected_value=expected_name, status="filling", source="resume_file", required=required)
                    try:
                        el = driver.find_element(By.CSS_SELECTOR, selector)
                        el.send_keys(str(Path(resume_path).resolve()))
                        actual_file = driver.execute_script(f"return ({READ_ACTUAL_VALUE_JS})(arguments[0], arguments[1]);", selector, "file")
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
                            missing_questions.append({
                                "field_key": f_key,
                                "question": clean_label or "Resume file upload",
                                "field_type": "file",
                                "required": True,
                                "options": [],
                                "category": "other",
                                "is_sensitive": False,
                            })
                    except Exception as exc:
                        add_log("file_warning", f"Could not upload file to {f_key}: {exc}", level="warning")
                        upsert_field_status(app_id, field_key=f_key, label=clean_label or "Resume Upload", field_type="file", expected_value=expected_name, status="failed", reason=str(exc)[:180], source="resume_file", required=required, log_event=True)
                elif required:
                    upsert_field_status(app_id, field_key=f_key, label=clean_label or "Resume Upload", field_type="file", status="manual_input_required", reason="No resume uploaded.", required=True, log_event=True)
                    missing_questions.append({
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

            supplied_val = supplied_answers.get(f_key) or supplied_answers.get(clean_label)
            if supplied_val is not None and str(supplied_val).strip() != "":
                resolved = {"status": "resolved", "answer": str(supplied_val), "source": "application_supplied", "memory_id": None}
            else:
                resolved = resolve_question_answer(user, clean_label, options=options)

            if resolved["status"] == "resolved":
                val = str(resolved["answer"])
                masked_exp = mask_preview_value(clean_label, val)
                src_name = resolved.get("source", "candidate_profile")
                try:
                    cur_val = driver.execute_script(f"return ({READ_ACTUAL_VALUE_JS})(arguments[0], arguments[1]);", selector, f_type)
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
                        sel = Select(driver.find_element(By.CSS_SELECTOR, selector))
                        try:
                            sel.select_by_visible_text(val)
                        except Exception:
                            sel.select_by_value(val)
                    elif f_type == "radio":
                        radios = driver.find_elements(By.CSS_SELECTOR, selector)
                        matched = False
                        for r_el in radios:
                            rv = (r_el.get_attribute("value") or "").strip()
                            if rv.lower() == val.lower() or val.lower() in rv.lower():
                                driver.execute_script("arguments[0].click();", r_el)
                                matched = True
                                break
                        if not matched:
                            raise ValueError(f"No matching radio option for '{val}'")
                    elif f_type == "checkbox":
                        chk = driver.find_element(By.CSS_SELECTOR, selector)
                        truthy = val.lower() in {"yes", "true", "1", "agree", "checked", "i agree"}
                        if truthy and not chk.is_selected():
                            driver.execute_script("arguments[0].click();", chk)
                        elif not truthy and chk.is_selected():
                            driver.execute_script("arguments[0].click();", chk)
                    else:
                        el = driver.find_element(By.CSS_SELECTOR, selector)
                        el.clear()
                        el.send_keys(val)
                        chk_val = driver.execute_script(f"return ({READ_ACTUAL_VALUE_JS})(arguments[0], arguments[1]);", selector, f_type)
                        ok_pre, _, _ = verify_field_value(val, chk_val, f_type)
                        if not ok_pre:
                            driver.execute_script(f"({SET_REACT_VALUE_JS})(arguments[0], arguments[1]);", selector, val)

                    update_live_state(app_id, stage="verifying_information", action_message=f"Verifying {clean_label}...")
                    actual_dom = driver.execute_script(f"return ({READ_ACTUAL_VALUE_JS})(arguments[0], arguments[1]);", selector, f_type)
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
                        missing_questions.append({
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
                        missing_questions.append({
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
                    missing_questions.append({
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

        # Capture the filled form screenshot for Preview!
        _capture(driver, "form_filled", f"Filled & verified {len(filled_answers)} field(s).", 80, stage="verifying_information", force=True)

        for mid in used_memory_ids:
            try:
                record_memory_usage(mid, application)
            except Exception:
                pass

        if missing_questions:
            _capture(driver, "waiting_for_info", f"Paused — {len(missing_questions)} missing answer(s) needed.", 78, status_override="waiting_for_info")
            return AutomationResult(
                outcome="waiting_for_info",
                adapter_code=f"selenium:{adapter.code}",
                pause_reason="missing_candidate_information",
                missing_questions=missing_questions,
                filled_answers=filled_answers,
                workflow_state={"url": driver.current_url, "engine": "selenium"},
                logs=logs,
            )

        # PREVIEW MODE: STOP before Submit so user reviews every filled field + screenshot!
        if preview_only or not auto_submit:
            add_log("preview_ready", f"Preview ready: {len(filled_answers)} field(s) filled. Stopped before Submit for your review.")
            _capture(
                driver,
                "ready_to_review",
                f"Preview ready ({len(filled_answers)} verified fields) — review and click Submit Application.",
                92,
                status_override="ready_to_review",
                stage="awaiting_review",
                force=True,
            )
            return AutomationResult(
                outcome="ready_to_review",
                adapter_code=f"selenium:{adapter.code}",
                pause_reason="preview_awaiting_final_submit",
                filled_answers=filled_answers,
                handoff_payload=handoff_snapshot,
                workflow_state={"url": driver.current_url, "engine": "selenium", "preview_ready": True},
                logs=logs,
            )

        if not adapter.supports_automated_submit:
            _capture(driver, "handoff_before_submit", adapter.notes, 95, status_override="ready_to_apply")
            return AutomationResult(
                outcome="manual_handoff",
                adapter_code=f"selenium:{adapter.code}",
                pause_reason="adapter_requires_manual_submit",
                filled_answers=filled_answers,
                handoff_payload=handoff_snapshot,
                logs=logs,
            )

        # Locate & click Submit button
        initial_url = driver.current_url
        submit_el = None
        for xp in [
            "//button[@id='submit_app']",
            "//button[@type='submit' and (contains(translate(., 'SUBMIT', 'submit'), 'submit') or contains(translate(., 'APPLY', 'apply'), 'apply'))]",
            "//input[@type='submit']",
            "//button[@type='submit']",
        ]:
            try:
                candidates = driver.find_elements(By.XPATH, xp)
                vis = next((c for c in candidates if c.is_displayed()), None)
                if vis:
                    submit_el = vis
                    break
            except Exception:
                continue

        if not submit_el:
            _capture(driver, "submit_not_found", "Submit button not found — ready for manual submit.", 95, status_override="ready_to_apply")
            return AutomationResult(
                outcome="manual_handoff",
                adapter_code=f"selenium:{adapter.code}",
                pause_reason="submit_button_not_found",
                filled_answers=filled_answers,
                handoff_payload=handoff_snapshot,
                logs=logs,
            )

        _capture(driver, "submitting", "Clicking Final Submit...", 92)
        submit_el.click()
        time.sleep(2.5)
        final_url = driver.current_url
        body_text = (driver.execute_script("return (document.body && document.body.innerText) || '';") or "")[:8000]
        body_low = body_text.lower()

        if any(err in body_low for err in ["this field is required", "please fix the errors", "submission failed"]):
            _capture(driver, "failed", "Form validation error after submit.", 100, status_override="application_failed")
            return AutomationResult(
                outcome="failed",
                adapter_code=f"selenium:{adapter.code}",
                error_message=body_text[:280],
                filled_answers=filled_answers,
                logs=logs,
            )

        conf_phrases = [
            "application submitted",
            "thank you for applying",
            "thanks for applying",
            "we have received your application",
            "application received",
            "successfully submitted",
            "your application has been submitted",
        ]
        url_hit = any(k in final_url.lower() for k in ["thank", "confirm", "submitted", "complete"]) and final_url != initial_url
        ref_m = re.search(r"(?:confirmation|reference|application)\s*(?:id|number|code|#)\s*[:\-]?\s*([A-Z0-9\-]{4,32})", body_text, re.I)
        ref_id = ref_m.group(1) if ref_m else ""

        if any(p in body_low for p in conf_phrases) or url_hit:
            _capture(driver, "verification", f"Submission verified! Ref: {ref_id or 'Confirmed'}", 100, status_override="submitted")
            return AutomationResult(
                outcome="submitted",
                adapter_code=f"selenium:{adapter.code}",
                confirmation_reference=ref_id,
                submission_evidence={"final_url": final_url, "confirmation_excerpt": body_text[:280], "engine": "selenium"},
                filled_answers=filled_answers,
                logs=logs,
            )

        _capture(driver, "verification", "Submit clicked; confirmation message ambiguous.", 100, status_override="submission_uncertain")
        return AutomationResult(
            outcome="submission_uncertain",
            adapter_code=f"selenium:{adapter.code}",
            submission_evidence={"final_url": final_url, "page_excerpt": body_text[:280], "engine": "selenium"},
            filled_answers=filled_answers,
            logs=logs,
        )

    except Exception as exc:
        logger.exception("Selenium automation error for %s: %s", job.apply_url, exc)
        add_log("exception", str(exc), level="error")
        update_live_state(app_id, step="error", action_message=str(exc)[:240], progress_pct=100, status="application_failed")
        return AutomationResult(
            outcome="failed",
            adapter_code=f"selenium:{adapter.code}",
            error_message=str(exc),
            handoff_payload=handoff_snapshot,
            logs=logs,
        )
    finally:
        if driver is not None:
            try:
                driver.quit()
            except Exception:
                pass


def scan_page_jobs_with_selenium(user, url: str, portal_code: str = "company_careers") -> dict[str, Any]:
    """
    Use Selenium with the user's own browser profile to read job listings rendered by
    JavaScript on a company career website OR a portal page where the user has already
    signed in manually. Stops cleanly if login/CAPTCHA/OTP appears.
    """
    from bs4 import BeautifulSoup
    from apps.job_sources.connectors import _get_or_create_company, save_normalized_job
    from apps.job_sources.models import JobSource
    from apps.matching.services import evaluate_job_match

    parsed = urlparse(url)
    host = parsed.netloc.lower()
    profile_dir = _user_profile_dir(user, portal_code or host)
    driver = None

    try:
        driver = create_selenium_driver(headless=True, profile_dir=profile_dir)
        driver.get(url)
        time.sleep(2.5)

        gated, gate_reason = _detect_security_gate_selenium(driver)
        if gated:
            return {"new_jobs": 0, "found": 0, "blocked": True, "message": gate_reason}

        html = driver.page_source or ""
        soup = BeautifulSoup(html, "lxml")
        found_items: list[dict[str, str]] = []
        seen_urls: set[str] = set()

        # 1. Portal-specific DOM extractors (LinkedIn, Naukri, Wellfound, Indeed, Internshala, Instahyre, YC)
        portal_items = _extract_portal_cards(soup, url, portal_code, host)
        found_items.extend(portal_items)
        for pi in portal_items:
            seen_urls.add(pi["apply_url"])

        # 2. Schema.org JobPosting JSON-LD
        for sc in soup.find_all("script", type="application/ld+json"):
            try:
                data = json.loads(sc.string or "{}")
            except Exception:
                continue
            nodes = data if isinstance(data, list) else [data]
            for node in nodes:
                if isinstance(node, dict) and node.get("@type") == "JobPosting":
                    j_url = str(node.get("url") or url)
                    if j_url in seen_urls:
                        continue
                    seen_urls.add(j_url)
                    org = node.get("hiringOrganization") or {}
                    comp_name = org.get("name", "") if isinstance(org, dict) else ""
                    loc = ""
                    jl = node.get("jobLocation")
                    if isinstance(jl, dict) and isinstance(jl.get("address"), dict):
                        addr = jl["address"]
                        loc = ", ".join(filter(None, [addr.get("addressLocality"), addr.get("addressCountry")]))
                    found_items.append({
                        "title": str(node.get("title") or "").strip(),
                        "company": str(comp_name or host.replace("www.", "").split(".")[0].title()).strip(),
                        "location": loc or "India / Remote",
                        "description": str(node.get("description") or "").strip(),
                        "apply_url": j_url,
                    })

        # 2. Visible job links rendered by SPA frameworks
        job_href_re = re.compile(r"(/jobs?/|/job-listings|/career|/positions?/|/opening|/internship|/role/|boards\.greenhouse|jobs\.lever|jobs\.ashby)", re.I)
        for a in soup.find_all("a", href=True):
            href = a["href"].strip()
            if not job_href_re.search(href):
                continue
            full_url = urljoin(url, href)
            if full_url in seen_urls or not full_url.startswith(("http://", "https://")):
                continue
            txt = " ".join(a.get_text(" ", strip=True).split())
            if len(txt) < 5 or len(txt) > 140:
                continue
            seen_urls.add(full_url)
            found_items.append({
                "title": txt,
                "company": host.replace("www.", "").split(".")[0].title(),
                "location": "See job posting",
                "description": f"Discovered via Selenium rendered scan from {url}",
                "apply_url": full_url,
            })
            if len(found_items) >= 40:
                break

        src_obj = JobSource.objects.filter(code=portal_code).first()
        new_count = 0
        for item in found_items:
            comp = _get_or_create_company(item["company"], careers_url=url)
            job, created = save_normalized_job(
                {
                    "source_code": portal_code,
                    "external_id": item["apply_url"][:240],
                    "title": item["title"][:240],
                    "location": item["location"],
                    "description": item["description"],
                    "apply_url": item["apply_url"],
                },
                comp,
                src_obj,
            )
            evaluate_job_match(user, job)
            if created:
                new_count += 1

        return {"new_jobs": new_count, "found": len(found_items), "blocked": False, "message": f"Found {len(found_items)} job(s), saved {new_count} new."}
    except Exception as exc:
        return {"new_jobs": 0, "found": 0, "blocked": False, "message": str(exc)}
    finally:
        if driver is not None:
            try:
                driver.quit()
            except Exception:
                pass


def launch_interactive_login_browser(user, url: str, portal_code: str) -> dict[str, Any]:
    """
    Launch a visible native desktop browser window (Windows 10/11 or Linux) bound to
    the user's isolated Selenium profile directory. Zero plaintext passwords stored.
    """
    return launch_visible_browser(user, url, portal_code=portal_code, engine="selenium")
