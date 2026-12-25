import uuid
from django.conf import settings
from django.db import models


class AutomationTask(models.Model):
    TASK_TYPES = [
        ("job_discovery", "Broad Job Discovery"),
        ("company_monitor", "Company Career Monitor"),
        ("match_refresh", "Recompute Job Matches"),
        ("reminder", "Application Reminder"),
    ]
    SCHEDULE_CHOICES = [
        ("manual", "Manual"),
        ("every_6h", "Every 6 hours"),
        ("every_12h", "Every 12 hours"),
        ("daily", "Daily"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="automation_tasks")
    name = models.CharField(max_length=160)
    task_type = models.CharField(max_length=32, choices=TASK_TYPES, default="job_discovery")
    schedule = models.CharField(max_length=24, choices=SCHEDULE_CHOICES, default="every_6h")
    is_enabled = models.BooleanField(default=True)
    is_paused = models.BooleanField(default=False)
    last_run_at = models.DateTimeField(null=True, blank=True)
    next_run_at = models.DateTimeField(null=True, blank=True)
    config = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "notifications_automation_task"
        ordering = ["-created_at"]


class AutomationRun(models.Model):
    STATUS_CHOICES = [
        ("running", "Running"),
        ("completed", "Completed"),
        ("failed", "Failed"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="automation_runs")
    task = models.ForeignKey(AutomationTask, on_delete=models.SET_NULL, null=True, blank=True, related_name="runs")
    trigger = models.CharField(max_length=40, default="manual")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="running")
    new_jobs_found = models.PositiveIntegerField(default=0)
    matches_updated = models.PositiveIntegerField(default=0)
    summary = models.JSONField(default=dict, blank=True)
    error_message = models.TextField(blank=True)
    started_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "notifications_automation_run"
        ordering = ["-started_at"]


class Notification(models.Model):
    TYPE_CHOICES = [
        ("discovery_complete", "Job Discovery Complete"),
        ("new_match", "New High-Match Job"),
        ("application_submitted", "Application Submitted"),
        ("submission_uncertain", "Submission Uncertain"),
        ("missing_info", "Missing Application Info"),
        ("manual_handoff", "Manual Handoff Ready"),
        ("application_failed", "Application Failed"),
        ("reminder", "Reminder"),
        ("system", "System"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    notification_type = models.CharField(max_length=32, choices=TYPE_CHOICES, default="system")
    title = models.CharField(max_length=220)
    message = models.TextField()
    is_read = models.BooleanField(default=False, db_index=True)
    related_job = models.ForeignKey("jobs.Job", on_delete=models.SET_NULL, null=True, blank=True)
    related_application = models.ForeignKey("applications.Application", on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = "notifications_notification"
        ordering = ["-created_at"]
