import uuid
from django.conf import settings
from django.db import models


class JobMatch(models.Model):
    CLASSIFICATION_CHOICES = [
        ("excellent", "Excellent Match (85-100%)"),
        ("strong", "Strong Match (75-84%)"),
        ("potential", "Potential Match (65-74%)"),
        ("weak", "Weak Match (<65%)"),
    ]
    ELIGIBILITY_CHOICES = [
        ("eligible", "Eligible"),
        ("conditional", "Conditional / Partial Gap"),
        ("ineligible", "Mandatory Eligibility Not Met"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="job_matches")
    job = models.ForeignKey("jobs.Job", on_delete=models.CASCADE, related_name="matches")

    overall_score = models.FloatField(default=0.0, db_index=True)
    classification = models.CharField(max_length=20, choices=CLASSIFICATION_CHOICES, default="weak")
    eligibility_status = models.CharField(max_length=20, choices=ELIGIBILITY_CHOICES, default="eligible")
    eligibility_warnings = models.JSONField(default=list, blank=True)

    technical_score = models.FloatField(default=0.0)
    role_score = models.FloatField(default=0.0)
    education_score = models.FloatField(default=0.0)
    experience_score = models.FloatField(default=0.0)
    location_score = models.FloatField(default=0.0)
    salary_score = models.FloatField(default=0.0)

    confirmed_matching_skills = models.JSONField(default=list, blank=True)
    partially_demonstrated_skills = models.JSONField(default=list, blank=True)
    missing_skills = models.JSONField(default=list, blank=True)
    mandatory_unmet = models.JSONField(default=list, blank=True)
    experience_gap_text = models.CharField(max_length=250, blank=True)
    explanation = models.TextField(blank=True)

    recommended_resume = models.ForeignKey(
        "resumes.Resume", on_delete=models.SET_NULL, null=True, blank=True, related_name="recommended_matches"
    )
    computed_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "matching_jobmatch"
        unique_together = [("user", "job")]
        ordering = ["-overall_score"]
