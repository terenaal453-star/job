import os
import uuid
from django.conf import settings
from django.db import models


def resume_upload_path(instance, filename):
    safe_name = os.path.basename(filename)
    return f"resumes/{instance.user_id}/{uuid.uuid4().hex}_{safe_name}"


def resume_version_upload_path(instance, filename):
    safe_name = os.path.basename(filename)
    return f"resume_versions/{instance.user_id}/{uuid.uuid4().hex}_{safe_name}"


class Resume(models.Model):
    ROLE_TAG_CHOICES = [
        ("general_fresher", "General Fresher"),
        ("software_developer", "Software Developer"),
        ("backend_developer", "Backend Developer"),
        ("frontend_developer", "Frontend Developer"),
        ("fullstack_developer", "Full-Stack Developer"),
        ("devops", "DevOps Engineer"),
        ("cloud_engineer", "Cloud Engineer"),
        ("ai_engineer", "AI / ML Engineer"),
        ("custom", "Custom"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="resumes")
    title = models.CharField(max_length=200)
    role_tag = models.CharField(max_length=40, choices=ROLE_TAG_CHOICES, default="general_fresher")
    file = models.FileField(upload_to=resume_upload_path)
    original_filename = models.CharField(max_length=255)
    file_format = models.CharField(max_length=16)
    file_size_bytes = models.PositiveIntegerField(default=0)
    sha256 = models.CharField(max_length=64, db_index=True)

    extracted_text = models.TextField(blank=True)
    parsed_payload = models.JSONField(default=dict, blank=True)
    parse_warnings = models.JSONField(default=list, blank=True)

    is_default = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "resumes_resume"
        ordering = ["-is_default", "-created_at"]


class ResumeVersion(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="resume_versions")
    base_resume = models.ForeignKey(Resume, on_delete=models.CASCADE, related_name="versions")
    target_job = models.ForeignKey(
        "jobs.Job", on_delete=models.SET_NULL, null=True, blank=True, related_name="tailored_resumes"
    )
    version_name = models.CharField(max_length=200)
    role_tag = models.CharField(max_length=40, default="software_developer")
    tailored_summary = models.TextField(blank=True)
    highlighted_skills = models.JSONField(default=list, blank=True)
    highlighted_projects = models.JSONField(default=list, blank=True)
    file = models.FileField(upload_to=resume_version_upload_path, null=True, blank=True)
    is_tailored = models.BooleanField(default=False)
    factual_integrity_verified = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "resumes_version"
        ordering = ["-created_at"]
