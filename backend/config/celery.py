import os
from celery import Celery
from celery.schedules import crontab

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

app = Celery("jobpilot")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()

app.conf.beat_schedule = {
    "run-due-automation-tasks-every-15-min": {
        "task": "apps.notifications.tasks.dispatch_due_automation_tasks",
        "schedule": crontab(minute="*/15"),
    },
    "check-company-careers-every-6-hours": {
        "task": "apps.notifications.tasks.scheduled_company_career_check",
        "schedule": crontab(minute=0, hour="*/6"),
    },
    "cleanup-expired-jobs-daily": {
        "task": "apps.notifications.tasks.cleanup_expired_jobs",
        "schedule": crontab(minute=30, hour=2),
    },
}
