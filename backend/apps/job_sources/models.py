import uuid
from django.conf import settings
from django.db import models


class JobSource(models.Model):
    CATEGORY_CHOICES = [
        ("public_ats", "Public ATS Connector"),
        ("public_api", "Public Job API"),
        ("rss_feed", "Public RSS / Atom Feed"),
        ("configurable_api", "Configurable API (Key Required)"),
        ("company_careers", "Company Career Website"),
        ("portal_assisted", "Job Portal (Authenticated Session / Handoff)"),
    ]
    STATUS_CHOICES = [
        ("verified_automated", "Automated Discovery & Supported Apply"),
        ("discovery_plus_ats_apply", "Automated Discovery + ATS Routing"),
        ("assisted_handoff", "Authenticated Assist / Prepared Handoff"),
        ("requires_credentials", "Requires API Credentials"),
        ("manual_handoff_only", "Manual Handoff Only"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="custom_job_sources",
        help_text="Null for built-in global sources; set to the owning user for custom portals.",
    )
    code = models.SlugField(max_length=64, unique=True)
    name = models.CharField(max_length=160)
    category = models.CharField(max_length=32, choices=CATEGORY_CHOICES)
    automation_status = models.CharField(max_length=36, choices=STATUS_CHOICES, default="assisted_handoff")

    # Explicit Capability Registry (Section 6A & Section 20)
    discovery_supported = models.BooleanField(default=False)
    job_details_supported = models.BooleanField(default=False)
    form_detection_supported = models.BooleanField(default=False)
    form_filling_supported = models.BooleanField(default=False)
    submission_supported = models.BooleanField(default=False)
    auth_required = models.BooleanField(default=False)
    manual_intervention_required = models.BooleanField(default=True)

    last_tested_at = models.DateTimeField(null=True, blank=True)
    known_limitations = models.TextField(blank=True)
    official_docs_url = models.URLField(max_length=500, blank=True)
    is_enabled = models.BooleanField(default=True)

    last_run_at = models.DateTimeField(null=True, blank=True)
    last_error = models.TextField(blank=True)
    total_jobs_discovered = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "job_sources_source"
        ordering = ["category", "name"]

    def __str__(self):
        return f"{self.name} ({self.code})"
