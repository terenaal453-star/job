import uuid
from django.conf import settings
from django.db import models
from django.utils import timezone


VERIFICATION_CHOICES = [
    ("unverified", "Unverified"),
    ("verified", "Verified by Candidate"),
    ("corrected", "Corrected by Candidate"),
    ("rejected", "Rejected"),
]


class CandidateProfile(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="candidate_profile",
    )
    full_name = models.CharField(max_length=200, blank=True)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=40, blank=True)
    location = models.CharField(max_length=200, blank=True)
    summary = models.TextField(blank=True)

    # Latest / primary education summary extracted from resume (not assumed from preferences)
    college_university = models.CharField(max_length=250, blank=True)
    degree = models.CharField(max_length=200, blank=True)
    branch = models.CharField(max_length=200, blank=True)
    graduation_year = models.PositiveIntegerField(null=True, blank=True)
    cgpa_or_percentage = models.CharField(max_length=40, blank=True)

    # Calculated strictly from Experience records (internships + employment), NEVER projects
    total_experience_years = models.FloatField(default=0.0)

    portfolio_links = models.JSONField(default=dict, blank=True)
    achievements = models.JSONField(default=list, blank=True)
    publications = models.JSONField(default=list, blank=True)

    # Per-field provenance:
    # {field_name: {"value": ..., "source": ..., "confidence": 0.9, "verification_status": "unverified", "last_updated": "..."}}
    field_metadata = models.JSONField(default=dict, blank=True)
    embedding_vector = models.JSONField(default=list, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "candidates_profile"

    def set_field_with_provenance(
        self,
        field_name: str,
        value,
        source: str,
        confidence: float,
        verification_status: str = "unverified",
        preserve_verified: bool = True,
    ) -> bool:
        """
        Update a field on CandidateProfile while preserving previously verified or corrected values
        when preserve_verified=True (e.g., during replacement resume upload).
        """
        meta = dict(self.field_metadata or {})
        existing_meta = meta.get(field_name, {})
        existing_status = existing_meta.get("verification_status", "unverified")
        current_val = getattr(self, field_name, None)

        if (
            preserve_verified
            and existing_status in {"verified", "corrected"}
            and current_val not in (None, "", [], {})
        ):
            return False

        setattr(self, field_name, value)
        meta[field_name] = {
            "value": value,
            "source": source,
            "confidence": round(float(confidence), 3),
            "verification_status": verification_status,
            "last_updated": timezone.now().isoformat(),
        }
        self.field_metadata = meta
        return True

    def mark_field_verified(self, field_name: str, new_value=None, corrected: bool = False):
        meta = dict(self.field_metadata or {})
        existing = meta.get(field_name, {})
        if new_value is not None:
            setattr(self, field_name, new_value)
            value = new_value
        else:
            value = getattr(self, field_name, "")
        meta[field_name] = {
            "value": value,
            "source": "candidate_manual" if corrected else existing.get("source", "candidate_confirmed"),
            "confidence": 1.0,
            "verification_status": "corrected" if corrected else "verified",
            "last_updated": timezone.now().isoformat(),
        }
        self.field_metadata = meta


class Education(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    profile = models.ForeignKey(CandidateProfile, on_delete=models.CASCADE, related_name="educations")
    institution = models.CharField(max_length=250)
    degree = models.CharField(max_length=200, blank=True)
    field_of_study = models.CharField(max_length=200, blank=True)
    start_year = models.PositiveIntegerField(null=True, blank=True)
    end_year = models.PositiveIntegerField(null=True, blank=True)
    grade = models.CharField(max_length=64, blank=True)
    source = models.CharField(max_length=120, default="resume")
    confidence = models.FloatField(default=0.8)
    verification_status = models.CharField(max_length=24, choices=VERIFICATION_CHOICES, default="unverified")
    last_updated = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "candidates_education"
        ordering = ["-end_year", "-start_year"]


class Skill(models.Model):
    PROFICIENCY_CHOICES = [
        ("unknown", "Unknown / Not Specified"),
        ("mentioned_in_project", "Mentioned in Project"),
        ("listed", "Listed on Resume"),
        ("beginner", "Beginner"),
        ("intermediate", "Intermediate"),
        ("advanced", "Advanced"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    profile = models.ForeignKey(CandidateProfile, on_delete=models.CASCADE, related_name="skills")
    name = models.CharField(max_length=120)
    canonical_name = models.CharField(max_length=120, db_index=True)
    category = models.CharField(max_length=40, default="other")
    proficiency = models.CharField(max_length=32, choices=PROFICIENCY_CHOICES, default="listed")
    source = models.CharField(max_length=120, default="resume")
    confidence = models.FloatField(default=0.85)
    verification_status = models.CharField(max_length=24, choices=VERIFICATION_CHOICES, default="unverified")
    last_updated = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "candidates_skill"
        unique_together = [("profile", "canonical_name")]
        ordering = ["category", "canonical_name"]


class Project(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    profile = models.ForeignKey(CandidateProfile, on_delete=models.CASCADE, related_name="projects")
    title = models.CharField(max_length=250)
    description = models.TextField(blank=True)
    technologies = models.JSONField(default=list, blank=True)
    role = models.CharField(max_length=120, blank=True)
    url = models.URLField(max_length=500, blank=True)
    start_date = models.CharField(max_length=40, blank=True)
    end_date = models.CharField(max_length=40, blank=True)
    source = models.CharField(max_length=120, default="resume")
    confidence = models.FloatField(default=0.8)
    verification_status = models.CharField(max_length=24, choices=VERIFICATION_CHOICES, default="unverified")
    last_updated = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "candidates_project"


class Experience(models.Model):
    EXPERIENCE_TYPES = [
        ("internship", "Internship"),
        ("full_time", "Full-Time Employment"),
        ("part_time", "Part-Time"),
        ("freelance", "Freelance / Contract"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    profile = models.ForeignKey(CandidateProfile, on_delete=models.CASCADE, related_name="experiences")
    company = models.CharField(max_length=200)
    title = models.CharField(max_length=200)
    experience_type = models.CharField(max_length=32, choices=EXPERIENCE_TYPES, default="internship")
    location = models.CharField(max_length=160, blank=True)
    start_date = models.CharField(max_length=40, blank=True)
    end_date = models.CharField(max_length=40, blank=True)
    is_current = models.BooleanField(default=False)
    duration_months = models.PositiveIntegerField(default=0)
    description = models.TextField(blank=True)
    technologies = models.JSONField(default=list, blank=True)
    source = models.CharField(max_length=120, default="resume")
    confidence = models.FloatField(default=0.8)
    verification_status = models.CharField(max_length=24, choices=VERIFICATION_CHOICES, default="unverified")
    last_updated = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "candidates_experience"


class Certification(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    profile = models.ForeignKey(CandidateProfile, on_delete=models.CASCADE, related_name="certifications")
    name = models.CharField(max_length=250)
    issuer = models.CharField(max_length=200, blank=True)
    issue_date = models.CharField(max_length=40, blank=True)
    expiry_date = models.CharField(max_length=40, blank=True)
    credential_id = models.CharField(max_length=120, blank=True)
    credential_url = models.URLField(max_length=500, blank=True)
    source = models.CharField(max_length=120, default="resume")
    confidence = models.FloatField(default=0.8)
    verification_status = models.CharField(max_length=24, choices=VERIFICATION_CHOICES, default="unverified")
    last_updated = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "candidates_certification"
