import logging
import threading
from datetime import timedelta
from django.conf import settings
from django.utils import timezone
from .models import AutomationRun, AutomationTask, Notification

logger = logging.getLogger(__name__)


def _next_run_delta(schedule: str) -> timedelta | None:
    if schedule == "every_6h":
        return timedelta(hours=6)
    if schedule == "every_12h":
        return timedelta(hours=12)
    if schedule == "daily":
        return timedelta(days=1)
    return None


def ensure_default_tasks(user):
    if not AutomationTask.objects.filter(user=user).exists():
        prefs = getattr(user, "preferences", None)
        sched = prefs.search_schedule if prefs else "every_6h"
        delta = _next_run_delta(sched)
        AutomationTask.objects.create(
            user=user,
            name="Scheduled Internet-Wide Job Discovery",
            task_type="job_discovery",
            schedule=sched,
            next_run_at=(timezone.now() + delta) if delta else None,
        )


def execute_discovery_run(user, task: AutomationTask | None = None, trigger: str = "manual") -> AutomationRun:
    from apps.job_sources.connectors import run_broad_discovery
    from apps.matching.services import match_jobs_for_user

    run = AutomationRun.objects.create(user=user, task=task, trigger=trigger, status="running")
    try:
        report = run_broad_discovery(user)
        matched = match_jobs_for_user(user)
        run.status = "completed"
        run.new_jobs_found = report.get("new_jobs", 0)
        run.matches_updated = matched
        run.summary = report
        run.finished_at = timezone.now()
        run.save()

        if task:
            task.last_run_at = timezone.now()
            delta = _next_run_delta(task.schedule)
            task.next_run_at = (timezone.now() + delta) if delta else None
            task.save(update_fields=["last_run_at", "next_run_at"])

        Notification.objects.create(
            user=user,
            notification_type="discovery_complete",
            title=f"Job Discovery Finished ({run.new_jobs_found} new jobs)",
            message=(
                f"Checked {report.get('companies_checked', 0)} company ATS boards and public feeds. "
                f"Found {run.new_jobs_found} new jobs and updated {matched} match scores."
            ),
        )
    except Exception as exc:
        run.status = "failed"
        run.error_message = str(exc)
        run.finished_at = timezone.now()
        run.save()
        logger.exception("Discovery run failed for user %s: %s", user.id, exc)
    return run


def dispatch_user_discovery(user, trigger: str = "manual", sync: bool = False) -> str:
    """
    Dispatch discovery via Celery when Redis broker is configured, otherwise
    run in a lightweight background daemon thread (or synchronously when sync=True).
    """
    ensure_default_tasks(user)
    task = AutomationTask.objects.filter(user=user, task_type="job_discovery").first()

    if sync or settings.TESTING:
        execute_discovery_run(user, task=task, trigger=trigger)
        return "completed_sync"

    if not settings.CELERY_TASK_ALWAYS_EAGER:
        from .tasks import run_discovery_for_user_task

        run_discovery_for_user_task.delay(str(user.id), trigger=trigger)
        return "queued_celery"

    def _bg():
        from django.db import close_old_connections

        close_old_connections()
        try:
            execute_discovery_run(user, task=task, trigger=trigger)
        finally:
            close_old_connections()

    threading.Thread(target=_bg, daemon=True, name=f"jobpilot-discover-{user.id}").start()
    return "started_background"
