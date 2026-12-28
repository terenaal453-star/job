import uuid
from django.conf import settings
from django.db import models


class Application(models.Model):
    STATUS_CHOICES = [
        ("discovered", "Discovered"),
        ("shortlisted", "Shortlisted"),
        ("ready_to_apply", "Ready to Apply"),
        ("ready_to_review", "Ready to Review (Preview Filled)"),
        ("login_required", "Login Required"),
        ("in_progress", "Application in Progress"),
        ("waiting_for_info", "Waiting for Candidate Information"),
        ("submitted", "Submitted"),
        ("submission_uncertain", "Submission Uncertain"),
        ("application_failed", "Application Failed"),
        ("assessment_received", "Assessment Received"),
        ("interview_scheduled", "Interview Scheduled"),
        ("rejected", "Rejected"),
        ("offer_received", "Offer Received"),
        ("withdrawn", "Withdrawn"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="applications")
    job = models.ForeignKey("jobs.Job", on_delete=models.CASCADE, related_name="applications")
    resume = models.ForeignKey(
        "resumes.Resume", on_delete=models.SET_NULL, null=True, blank=True, related_name="applications"
    )
    resume_version = models.ForeignKey(
        "resumes.ResumeVersion", on_delete=models.SET_NULL, null=True, blank=True, related_name="applications"
    )

    status = models.CharField(max_length=32, choices=STATUS_CHOICES, default="ready_to_apply", db_index=True)
    adapter_used = models.CharField(max_length=64, blank=True)
    match_score = models.FloatField(default=0.0)

    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)

    confirmation_reference = models.CharField(max_length=255, blank=True)
    submission_evidence = models.JSONField(default=dict, blank=True)
    error_message = models.TextField(blank=True)

    # Interrupted workflow persistence for safe resumption
    pause_reason = models.CharField(max_length=64, blank=True)
    missing_questions = models.JSONField(default=list, blank=True)
    supplied_answers = models.JSONField(default=dict, blank=True)
    workflow_state = models.JSONField(default=dict, blank=True)
    handoff_payload = models.JSONField(default=dict, blank=True)

    interview_date = models.DateTimeField(null=True, blank=True)
    interview_notes = models.TextField(blank=True)
    notes = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "applications_application"
        unique_together = [("user", "job")]
        ordering = ["-updated_at"]

    def __str__(self):
        return f"{self.job.title} @ {self.job.company.name} [{self.status}]"


class ApplicationAnswer(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    application = models.ForeignKey(Application, on_delete=models.CASCADE, related_name="answers")
    field_key = models.CharField(max_length=200)
    question_text = models.TextField()
    answer_text = models.TextField()
    field_type = models.CharField(max_length=40, default="text")
    source = models.CharField(max_length=80, default="candidate_profile")
    memory = models.ForeignKey(
        "candidate_memory.CandidateMemory",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="application_answers",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "applications_answer"


class ApplicationLog(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    application = models.ForeignKey(Application, on_delete=models.CASCADE, related_name="logs")
    step = models.CharField(max_length=100)
    level = models.CharField(max_length=20, default="info")
    message = models.TextField()
    details = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "applications_log"
        ordering = ["created_at"]
