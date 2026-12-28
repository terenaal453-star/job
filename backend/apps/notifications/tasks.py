from datetime import timedelta
from celery import shared_task
from django.contrib.auth import get_user_model
from django.utils import timezone
from apps.jobs.models import Job
from .models import AutomationTask
from .services import execute_discovery_run

User = get_user_model()


@shared_task(bind=True, max_retries=2, default_retry_delay=60)
def run_discovery_for_user_task(self, user_id: str, trigger: str = "scheduled"):
    user = User.objects.filter(id=user_id, is_active=True).first()
    if not user:
        return {"error": "user_not_found_or_inactive"}
    task = AutomationTask.objects.filter(user=user, task_type="job_discovery").first()
    if task and task.user_id != user.id:
        return {"error": "ownership_mismatch"}
    run = execute_discovery_run(user, task=task, trigger=trigger)
    return {"run_id": str(run.id), "status": run.status, "new_jobs": run.new_jobs_found}


@shared_task
def dispatch_due_automation_tasks():
    now = timezone.now()
    due = AutomationTask.objects.filter(
        is_enabled=True,
        is_paused=False,
        next_run_at__isnull=False,
        next_run_at__lte=now,
    ).exclude(schedule="manual")
    count = 0
    for task in due:
        run_discovery_for_user_task.delay(str(task.user_id), trigger="scheduled")
        count += 1
    return {"dispatched": count}


@shared_task
def scheduled_company_career_check():
    from apps.companies.models import Company
    from apps.job_sources.connectors import sync_company_jobs

    total_new = 0
    for company in Company.objects.exclude(connector_status="paused"):
        created, _, _ = sync_company_jobs(company)
        total_new += created
    return {"new_jobs": total_new}


@shared_task
def cleanup_expired_jobs():
    cutoff = timezone.now() - timedelta(days=60)
    updated = Job.objects.filter(is_active=True, published_at__lt=cutoff).update(is_active=False)
    return {"expired_marked": updated}
