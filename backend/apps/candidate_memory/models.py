import uuid
from django.conf import settings
from django.db import models


class CandidateMemory(models.Model):
    CATEGORY_CHOICES = [
        ("personal_info", "Personal Information"),
        ("contact_details", "Contact Details"),
        ("education", "Education"),
        ("technical_skills", "Technical Skills"),
        ("projects", "Projects"),
        ("employment", "Employment"),
        ("internships", "Internships"),
        ("certifications", "Certifications"),
        ("salary_expectations", "Salary Expectations"),
        ("preferred_locations", "Preferred Locations"),
        ("availability", "Availability"),
        ("work_authorization", "Work Authorization"),
        ("employment_declarations", "Employment Declarations"),
        ("other", "Other Application Questions"),
    ]
    VERIFICATION_CHOICES = [
        ("pending", "Pending Confirmation"),
        ("verified", "Verified by Candidate"),
        ("corrected", "Corrected by Candidate"),
        ("rejected", "Rejected"),
    ]
    REUSE_CHOICES = [
        ("always", "Reuse automatically for equivalent questions"),
        ("ask_each_time", "Ask confirmation each time"),
        ("never", "Do not reuse"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="candidate_memories")

    original_question = models.TextField()
    normalized_question = models.CharField(max_length=500, db_index=True)
    answer = models.TextField()
    category = models.CharField(max_length=40, choices=CATEGORY_CHOICES, default="other")
    source = models.CharField(max_length=80, default="candidate_prompt")
    verification_status = models.CharField(max_length=24, choices=VERIFICATION_CHOICES, default="verified")
    confidence = models.FloatField(default=1.0)
    last_confirmed_at = models.DateTimeField(null=True, blank=True)
    reuse_permission = models.CharField(max_length=24, choices=REUSE_CHOICES, default="always")
    is_sensitive = models.BooleanField(default=False)

    application_history = models.JSONField(default=list, blank=True)
    embedding_vector = models.JSONField(default=list, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "candidate_memory_entry"
        ordering = ["-updated_at"]


class AnswerVerification(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    memory = models.ForeignKey(CandidateMemory, on_delete=models.CASCADE, related_name="verifications")
    application = models.ForeignKey(
        "applications.Application", on_delete=models.SET_NULL, null=True, blank=True, related_name="answer_verifications"
    )
    verified_by_user = models.BooleanField(default=True)
    previous_answer = models.TextField(blank=True)
    confirmed_answer = models.TextField()
    notes = models.TextField(blank=True)
    verified_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "candidate_memory_verification"
        ordering = ["-verified_at"]
