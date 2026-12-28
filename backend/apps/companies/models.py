import uuid
from django.conf import settings
from django.db import models


class Company(models.Model):
    ATS_CHOICES = [
        ("greenhouse", "Greenhouse"),
        ("lever", "Lever"),
        ("ashby", "Ashby"),
        ("smartrecruiters", "SmartRecruiters"),
        ("workable", "Workable"),
        ("amazon_jobs", "Amazon Jobs Public API"),
        ("atlassian_careers", "Atlassian Careers Public API"),
        ("custom_jsonld", "Custom Career Page (JSON-LD/HTML)"),
        ("unknown", "Unknown / Manual"),
    ]
    STATUS_CHOICES = [
        ("active", "Active"),
        ("error", "Connector Error"),
        ("unsupported", "Unsupported / Manual Only"),
        ("paused", "Paused"),
    ]
    METHOD_CHOICES = [
        ("ats_api_and_form", "ATS API + Automated Form"),
        ("career_page_form", "Career Page Form"),
        ("external_handoff", "Manual / External Handoff"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=200, db_index=True)
    slug = models.SlugField(max_length=220, unique=True)
    website = models.URLField(max_length=500, blank=True)
    careers_url = models.URLField(max_length=500, blank=True)
    ats_platform = models.CharField(max_length=32, choices=ATS_CHOICES, default="unknown")
    ats_board_token = models.CharField(max_length=160, blank=True)
    industry = models.CharField(max_length=160, blank=True)
    company_type = models.CharField(max_length=80, default="product")
    locations = models.JSONField(default=list, blank=True)
    hires_freshers = models.BooleanField(default=True)

    connector_status = models.CharField(max_length=24, choices=STATUS_CHOICES, default="active")
    last_checked_at = models.DateTimeField(null=True, blank=True)
    last_error = models.TextField(blank=True)
    available_jobs_count = models.PositiveIntegerField(default=0)
    application_method = models.CharField(max_length=32, choices=METHOD_CHOICES, default="ats_api_and_form")

    added_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="added_companies"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "companies_company"
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.ats_platform})"
