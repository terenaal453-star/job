import hashlib
import uuid
from django.conf import settings
from django.db import models


def build_job_dedupe_key(company_name: str, title: str, source_code: str, external_id: str, apply_url: str) -> str:
    if source_code and external_id:
        raw = f"{source_code.lower()}::{external_id.strip()}"
    else:
        raw = f"{(company_name or '').strip().lower()}::{(title or '').strip().lower()}::{(apply_url or '').strip().lower()}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class Job(models.Model):
    WORK_MODE_CHOICES = [
        ("remote", "Remote"),
        ("hybrid", "Hybrid"),
        ("onsite", "Onsite"),
        ("unspecified", "Unspecified"),
    ]
    EMPLOYMENT_CHOICES = [
        ("full_time", "Full-Time"),
        ("internship", "Internship"),
        ("graduate_trainee", "Graduate Trainee"),
        ("contract", "Contract"),
        ("part_time", "Part-Time"),
    ]
    EXPERIENCE_CHOICES = [
        ("fresher", "Fresher / Graduate"),
        ("entry_level", "Entry Level (0-2 yrs)"),
        ("junior", "Junior (1-3 yrs)"),
        ("mid", "Mid-Level (3-5 yrs)"),
        ("senior", "Senior (5+ yrs)"),
        ("unspecified", "Unspecified"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    company = models.ForeignKey("companies.Company", on_delete=models.CASCADE, related_name="jobs")
    source = models.ForeignKey(
        "job_sources.JobSource", on_delete=models.SET_NULL, null=True, blank=True, related_name="jobs"
    )
    source_code = models.CharField(max_length=64, db_index=True)
    external_id = models.CharField(max_length=255, blank=True)
    dedupe_key = models.CharField(max_length=64, unique=True)

    title = models.CharField(max_length=250, db_index=True)
    normalized_title = models.CharField(max_length=250, blank=True)
    location = models.CharField(max_length=250, blank=True, db_index=True)
    country = models.CharField(max_length=100, blank=True, db_index=True)
    city = models.CharField(max_length=120, blank=True, db_index=True)
    work_mode = models.CharField(max_length=20, choices=WORK_MODE_CHOICES, default="unspecified")
    employment_type = models.CharField(max_length=24, choices=EMPLOYMENT_CHOICES, default="full_time")
    experience_level = models.CharField(max_length=24, choices=EXPERIENCE_CHOICES, default="unspecified")
    min_experience_years = models.FloatField(default=0.0)
    max_experience_years = models.FloatField(null=True, blank=True)

    salary_text = models.CharField(max_length=160, blank=True)
    salary_min_lpa = models.FloatField(null=True, blank=True)
    salary_max_lpa = models.FloatField(null=True, blank=True)
    salary_currency = models.CharField(max_length=16, blank=True)

    description = models.TextField(blank=True)
    skills_required = models.JSONField(default=list, blank=True)
    education_required = models.CharField(max_length=200, blank=True)
    apply_url = models.URLField(max_length=800)
    ats_platform = models.CharField(max_length=32, default="unknown")

    published_at = models.DateTimeField(null=True, blank=True, db_index=True)
    application_deadline = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)
    last_verified_active_at = models.DateTimeField(null=True, blank=True)
    prompt_injection_flagged = models.BooleanField(default=False)

    raw_metadata = models.JSONField(default=dict, blank=True)
    embedding_vector = models.JSONField(default=list, blank=True)

    discovered_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "jobs_job"
        ordering = ["-published_at", "-discovered_at"]
        indexes = [
            models.Index(fields=["source_code", "external_id"]),
            models.Index(fields=["is_active", "published_at"]),
        ]

    def __str__(self):
        return f"{self.title} @ {self.company.name}"


class SavedJob(models.Model):
    STATE_CHOICES = [
        ("saved", "Saved"),
        ("shortlisted", "Shortlisted"),
        ("ignored", "Ignored"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="saved_jobs")
    job = models.ForeignKey(Job, on_delete=models.CASCADE, related_name="saved_by_users")
    state = models.CharField(max_length=20, choices=STATE_CHOICES, default="saved")
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "jobs_saved"
        unique_together = [("user", "job")]
