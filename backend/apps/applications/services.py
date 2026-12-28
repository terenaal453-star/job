import logging
import threading
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from django.conf import settings
from django.db import OperationalError, close_old_connections, transaction
from django.utils import timezone

from apps.audit.services import log_audit
from apps.browser_automation.engine import execute_application_automation
from apps.browser_automation.live_preview import init_live_state, update_live_state
from apps.candidate_memory.models import CandidateMemory
from apps.candidate_memory.services import save_candidate_memory_answer
from apps.job_sources.connectors import check_job_is_still_accepting
from apps.matching.models import JobMatch
from apps.matching.services import evaluate_job_match
from apps.notifications.models import Notification
from apps.resumes.models import Resume, ResumeVersion
from apps.resumes.services import recommend_resume_for_job
from .excel import generate_application_workbook
from .models import Application, ApplicationAnswer, ApplicationLog

logger = logging.getLogger(__name__)


def _is_local_url(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return host in {"127.0.0.1", "localhost", "testserver"}


def _safe_refresh_excel(user):
    try:
        generate_application_workbook(user)
    except Exception as exc:
        logger.warning("Failed to refresh Excel tracker for user %s: %s", user.id, exc)


def _retry_db(fn, retries: int = 5, delay: float = 0.25):
    """Retry short SQLite writes if a concurrent discovery thread momentarily holds a lock."""
    last_exc = None
    for attempt in range(retries):
        try:
            return fn()
        except OperationalError as exc:
            if "locked" not in str(exc).lower() or attempt == retries - 1:
                raise
            last_exc = exc
            time.sleep(delay * (attempt + 1))
    raise last_exc


def _finalize_automation_run(
    user,
    job,
    app,
    resume_path: str,
    skip_live_precheck: bool,
    auto_submit: bool,
    preview_only: bool = False,
    browser_engine: str = "playwright",
    request=None,
):
    # Check if job posting is still active (skip HTTP precheck for local mock ATS test servers)
    if not skip_live_precheck and not _is_local_url(job.apply_url):
        update_live_state(str(app.id), step="precheck", action_message="Checking if job posting is still active...", current_url=job.apply_url, progress_pct=10)
        is_open, open_msg = check_job_is_still_accepting(job)
        if not is_open:
            def _save_expired():
                app.status = "application_failed"
                app.error_message = open_msg
                app.completed_at = timezone.now()
                app.save()
                ApplicationLog.objects.create(application=app, step="expired_check", level="error", message=open_msg)
            _retry_db(_save_expired)
            update_live_state(str(app.id), step="expired_check", action_message=open_msg, progress_pct=100, status="application_failed")
            _safe_refresh_excel(user)
            return app, 410

    if browser_engine == "selenium":
        from apps.browser_automation.selenium_engine import execute_selenium_application

        result = execute_selenium_application(
            user=user,
            job=job,
            application=app,
            resume_path=resume_path,
            supplied_answers=app.supplied_answers or {},
            auto_submit=auto_submit,
            preview_only=preview_only,
        )
    else:
        result = execute_application_automation(
            user=user,
            job=job,
            application=app,
            resume_path=resume_path,
            supplied_answers=app.supplied_answers or {},
            auto_submit=auto_submit,
            preview_only=preview_only,
        )

    def _persist():
        for entry in result.logs:
            ApplicationLog.objects.create(
                application=app,
                step=entry["step"],
                level=entry.get("level", "info"),
                message=entry["message"],
                details=entry.get("details", {}),
            )

        ApplicationAnswer.objects.filter(application=app).delete()
        for ans in result.filled_answers:
            mem_obj = CandidateMemory.objects.filter(id=ans.get("memory_id")).first() if ans.get("memory_id") else None
            ApplicationAnswer.objects.create(
                application=app,
                field_key=str(ans.get("field_key", ""))[:200],
                question_text=str(ans.get("question_text", "")),
                answer_text=str(ans.get("answer_text", "")),
                field_type=str(ans.get("field_type", "text"))[:40],
                source=str(ans.get("source", "candidate_profile"))[:80],
                memory=mem_obj,
            )

        app.adapter_used = result.adapter_code
        app.pause_reason = result.pause_reason
        app.missing_questions = result.missing_questions
        app.workflow_state = result.workflow_state
        app.handoff_payload = result.handoff_payload
        app.confirmation_reference = result.confirmation_reference
        app.submission_evidence = result.submission_evidence
        app.error_message = result.error_message

        if result.outcome == "submitted":
            app.status = "submitted"
            app.submitted_at = timezone.now()
            app.completed_at = timezone.now()
            app.missing_questions = []
            Notification.objects.create(
                user=user,
                notification_type="application_submitted",
                title=f"Application Submitted: {job.title}",
                message=f"Verified submission to {job.company.name}. Ref: {app.confirmation_reference or 'Confirmed on page'}.",
                related_application=app,
                related_job=job,
            )
        elif result.outcome == "submission_uncertain":
            app.status = "submission_uncertain"
            app.completed_at = timezone.now()
            Notification.objects.create(
                user=user,
                notification_type="submission_uncertain",
                title=f"Verify Submission: {job.title}",
                message=f"Submit was clicked at {job.company.name}, but confirmation was ambiguous. Please review.",
                related_application=app,
                related_job=job,
            )
        elif result.outcome == "waiting_for_info":
            app.status = "waiting_for_info"
            Notification.objects.create(
                user=user,
                notification_type="missing_info",
                title=f"Input Needed: {job.title}",
                message=f"{len(result.missing_questions)} question(s) needed to complete application to {job.company.name}.",
                related_application=app,
                related_job=job,
            )
        elif result.outcome == "ready_to_review":
            app.status = "ready_to_review"
            Notification.objects.create(
                user=user,
                notification_type="system",
                title=f"Preview Ready: {job.title}",
                message=f"AI filled {len(result.filled_answers)} field(s) for {job.company.name}. Review and click Final Submit.",
                related_application=app,
                related_job=job,
            )
        elif result.outcome == "manual_handoff":
            app.status = "ready_to_apply"
            Notification.objects.create(
                user=user,
                notification_type="manual_handoff",
                title=f"Manual Handoff Ready: {job.title}",
                message=result.error_message or f"Prepared resume and verified answers for {job.company.name}.",
                related_application=app,
                related_job=job,
            )
        else:
            app.status = "application_failed"
            app.completed_at = timezone.now()
            Notification.objects.create(
                user=user,
                notification_type="application_failed",
                title=f"Application Failed: {job.title}",
                message=result.error_message or f"Failed while applying to {job.company.name}.",
                related_application=app,
                related_job=job,
            )

        app.save()
        log_audit(
            user,
            f"application.{app.status}",
            "Application",
            str(app.id),
            {"job_id": str(job.id), "adapter": app.adapter_used, "ref": app.confirmation_reference},
            request=request,
        )

    _retry_db(_persist)
    update_live_state(str(app.id), status=app.status, progress_pct=100 if app.status not in {"waiting_for_info", "ready_to_review"} else 92)
    _safe_refresh_excel(user)
    return app, 200


def initiate_or_resume_application(
    user,
    job,
    resume_id: str | None = None,
    resume_version_id: str | None = None,
    extra_answers: dict[str, str] | None = None,
    skip_live_precheck: bool = False,
    async_mode: bool | None = None,
    mode: str = "apply",
    engine_override: str | None = None,
    request=None,
) -> tuple[Application, int]:
    """
    Core One-Click Application workflow orchestrator.
    mode:
      - 'preview': fills every known field, captures screenshot, stops BEFORE submit ('ready_to_review').
      - 'submit': submits the application (final submit button).
      - 'apply': respects user's auto_submit_when_confident policy.
    """
    if async_mode is None:
        async_mode = not getattr(settings, "TESTING", False)

    existing = Application.objects.filter(user=user, job=job).first()
    if existing and existing.status == "submitted":
        return existing, 409

    # Resolve resume version/file
    resume_version = None
    resume = None
    if resume_version_id:
        resume_version = ResumeVersion.objects.filter(id=resume_version_id, user=user).first()
        if resume_version:
            resume = resume_version.base_resume
    if not resume and resume_id:
        resume = Resume.objects.filter(id=resume_id, user=user, is_active=True).first()
    if not resume and existing and existing.resume:
        resume = existing.resume
    if not resume:
        match_obj = JobMatch.objects.filter(user=user, job=job).first()
        resume = (match_obj.recommended_resume if match_obj else None) or recommend_resume_for_job(user, job)

    if not resume:
        app, _ = _retry_db(lambda: Application.objects.get_or_create(
            user=user,
            job=job,
            defaults={
                "status": "application_failed",
                "error_message": "No resume uploaded yet. Please upload a resume before applying.",
            },
        ))
        return app, 400

    resume_path = ""
    if resume_version and resume_version.file and Path(resume_version.file.path).exists():
        resume_path = resume_version.file.path
    elif resume.file and Path(resume.file.path).exists():
        resume_path = resume.file.path

    match_obj = JobMatch.objects.filter(user=user, job=job).first() or evaluate_job_match(user, job)

    def _upsert_app():
        with transaction.atomic():
            app_obj, _ = Application.objects.get_or_create(
                user=user,
                job=job,
                defaults={
                    "resume": resume,
                    "resume_version": resume_version,
                    "match_score": match_obj.overall_score,
                    "status": "in_progress",
                    "started_at": timezone.now(),
                },
            )
            app_obj.resume = resume
            app_obj.resume_version = resume_version
            app_obj.match_score = match_obj.overall_score
            app_obj.status = "in_progress"
            app_obj.error_message = ""
            app_obj.pause_reason = ""
            if not app_obj.started_at:
                app_obj.started_at = timezone.now()
            merged_answers = dict(app_obj.supplied_answers or {})
            if extra_answers:
                merged_answers.update({k: str(v) for k, v in extra_answers.items() if v is not None})
            app_obj.supplied_answers = merged_answers
            app_obj.save()
            ApplicationLog.objects.create(
                application=app_obj,
                step="apply_initiated",
                level="info",
                message=f"Started application workflow for {job.title} @ {job.company.name}.",
            )
            return app_obj

    app = _retry_db(_upsert_app)
    prefs = getattr(user, "preferences", None)
    # Non-negotiable safety: clicking Apply ALWAYS pauses in Review/Preview mode unless
    # the user explicitly triggers final submission (mode="submit" / confirm-submit).
    if mode == "submit":
        preview_only = False
        auto_submit = True
    else:
        preview_only = True
        auto_submit = False

    browser_engine = (engine_override or (getattr(prefs, "browser_engine", "playwright") if prefs else "playwright")).lower()
    if browser_engine not in {"playwright", "selenium"}:
        browser_engine = "playwright"
    init_live_state(str(app.id), job.apply_url, owner_id=str(user.id), engine=browser_engine)

    if async_mode:
        app_id = app.id
        job_id = job.id
        user_id = user.id

        def _worker():
            close_old_connections()
            try:
                from django.contrib.auth import get_user_model
                from apps.jobs.models import Job

                u = get_user_model().objects.get(id=user_id)
                if not u.is_active:
                    return
                j = Job.objects.select_related("company").get(id=job_id)
                a = Application.objects.get(id=app_id, user=u)
                _finalize_automation_run(
                    u, j, a, resume_path, skip_live_precheck, auto_submit,
                    preview_only=preview_only, browser_engine=browser_engine, request=None,
                )
            except Exception as exc:
                logger.exception("Async application worker crashed for %s: %s", app_id, exc)
                update_live_state(str(app_id), step="error", action_message=str(exc)[:240], progress_pct=100, status="application_failed")
                try:
                    a = Application.objects.filter(id=app_id).first()
                    if a:
                        a.status = "application_failed"
                        a.error_message = str(exc)
                        a.completed_at = timezone.now()
                        a.save(update_fields=["status", "error_message", "completed_at"])
                except Exception:
                    pass
            finally:
                close_old_connections()

        threading.Thread(target=_worker, daemon=True, name=f"jobpilot-apply-{app_id}").start()
        return app, 200

    return _finalize_automation_run(
        user, job, app, resume_path, skip_live_precheck, auto_submit,
        preview_only=preview_only, browser_engine=browser_engine, request=request,
    )


def confirm_submit_application(
    user,
    application: Application,
    edited_answers: dict[str, str] | None = None,
    engine_override: str | None = None,
    request=None,
) -> tuple[Application, int]:
    """Apply any user edits from the Preview modal and perform the final Submit."""
    supplied = dict(application.supplied_answers or {})
    if edited_answers:
        for k, v in edited_answers.items():
            if v is not None and str(v).strip() != "":
                supplied[str(k)] = str(v)
    application.supplied_answers = supplied
    application.save(update_fields=["supplied_answers", "updated_at"])
    return initiate_or_resume_application(
        user=user,
        job=application.job,
        resume_id=str(application.resume_id) if application.resume_id else None,
        resume_version_id=str(application.resume_version_id) if application.resume_version_id else None,
        extra_answers=supplied,
        skip_live_precheck=_is_local_url(application.job.apply_url),
        mode="submit",
        engine_override=engine_override,
        request=request,
    )


def supply_answers_and_resume(
    user,
    application: Application,
    answers_list: list[dict[str, Any]],
    request=None,
) -> tuple[Application, int]:
    """
    Save candidate-supplied answers (storing confirmed answers in CandidateMemory),
    then automatically resume the application workflow.
    """
    supplied = dict(application.supplied_answers or {})
    for item in answers_list:
        field_key = str(item.get("field_key") or "").strip()
        question = str(item.get("question") or field_key).strip()
        answer = str(item.get("answer") or "").strip()
        save_to_mem = bool(item.get("save_to_memory", True))
        reuse_perm = item.get("reuse_permission")

        if not answer:
            continue
        if field_key:
            supplied[field_key] = answer
        if question:
            supplied[question] = answer

        if save_to_mem and question:
            try:
                save_candidate_memory_answer(
                    user=user,
                    question=question,
                    answer=answer,
                    category=item.get("category"),
                    source="candidate_prompt",
                    reuse_permission=reuse_perm,
                    confirmed=True,
                    application=application,
                )
            except ValueError as exc:
                return application, 400

    application.supplied_answers = supplied
    application.save(update_fields=["supplied_answers", "updated_at"])

    return initiate_or_resume_application(
        user=user,
        job=application.job,
        resume_id=str(application.resume_id) if application.resume_id else None,
        resume_version_id=str(application.resume_version_id) if application.resume_version_id else None,
        extra_answers=supplied,
        skip_live_precheck=_is_local_url(application.job.apply_url),
        request=request,
    )
