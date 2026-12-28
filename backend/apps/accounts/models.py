import uuid
from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models


def default_preferred_locations():
    return ["Maharashtra", "Bengaluru", "Hyderabad", "Chennai", "Mumbai"]


def default_employment_types():
    return ["full_time", "internship", "graduate_trainee"]


def default_preferred_roles():
    return [
        "Software Engineer",
        "Software Developer",
        "Python Developer",
        "Backend Developer",
        "Full-Stack Developer",
        "Frontend Developer",
        "DevOps Engineer",
        "Cloud Engineer",
        "Cloud Support Engineer",
        "Graduate Engineer Trainee",
        "Associate Software Engineer",
        "Junior Software Engineer",
        "Technical Support Engineer",
        "AI Software Engineer",
    ]


class User(AbstractUser):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(unique=True, db_index=True)
    full_name = models.CharField(max_length=200, blank=True)
    phone = models.CharField(max_length=40, blank=True)
    location = models.CharField(max_length=200, blank=True)

    # Verification, terms, brute-force lockout & MFA security fields
    email_verified = models.BooleanField(default=False)
    terms_accepted_at = models.DateTimeField(null=True, blank=True)
    mfa_enabled = models.BooleanField(default=False)
    mfa_secret = models.CharField(max_length=64, blank=True)
    failed_login_attempts = models.PositiveIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    last_password_change_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    REQUIRED_FIELDS = ["email"]

    class Meta:
        db_table = "accounts_user"

    def save(self, *args, **kwargs):
        if self.email:
            self.email = self.email.strip().lower()
        super().save(*args, **kwargs)


class AuthToken(models.Model):
    """
    Single-use, time-limited, SHA-256-hashed token for email verification and
    password reset. Raw tokens are NEVER stored in the database.
    """

    PURPOSE_CHOICES = [
        ("email_verification", "Email Verification"),
        ("password_reset", "Password Reset"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="auth_tokens")
    purpose = models.CharField(max_length=32, choices=PURPOSE_CHOICES, db_index=True)
    token_hash = models.CharField(max_length=64, unique=True, db_index=True)
    expires_at = models.DateTimeField(db_index=True)
    used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "accounts_auth_token"
        indexes = [models.Index(fields=["user", "purpose", "used_at"])]


class UserSessionRecord(models.Model):
    """Tracks active server-side Django sessions for session management & revocation."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="session_records")
    session_key = models.CharField(max_length=64, unique=True, db_index=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=300, blank=True)
    remember_me = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    last_seen_at = models.DateTimeField(auto_now=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "accounts_session_record"
        ordering = ["-last_seen_at"]


class UserPreference(models.Model):
    SCHEDULE_CHOICES = [
        ("manual", "Manual only"),
        ("every_6h", "Every 6 hours"),
        ("every_12h", "Every 12 hours"),
        ("daily", "Daily"),
    ]
    AI_PROVIDER_CHOICES = [
        ("local", "Local Deterministic + TF-IDF"),
        ("ollama", "Local Ollama LLM"),
        ("openai", "External OpenAI-Compatible API"),
    ]
    BROWSER_ENGINE_CHOICES = [
        ("playwright", "Playwright Chromium"),
        ("selenium", "Selenium WebDriver"),
    ]

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="preferences")
    preferred_qualification = models.CharField(
        max_length=200, default="B.Tech Computer Science and Engineering"
    )
    preferred_institution = models.CharField(max_length=200, default="VIT Bhopal")
    expected_graduation_year = models.PositiveIntegerField(default=2027)
    target_experience_level = models.CharField(max_length=64, default="fresher")
    salary_min_lpa = models.FloatField(default=8.0)
    salary_max_lpa = models.FloatField(default=10.0)
    salary_currency = models.CharField(max_length=12, default="INR")
    primary_location = models.CharField(max_length=120, default="Maharashtra")
    preferred_locations = models.JSONField(default=default_preferred_locations)
    employment_types = models.JSONField(default=default_employment_types)
    preferred_roles = models.JSONField(default=default_preferred_roles)
    open_to_remote = models.BooleanField(default=True)

    weight_technical = models.PositiveIntegerField(default=30)
    weight_role = models.PositiveIntegerField(default=25)
    weight_education = models.PositiveIntegerField(default=15)
    weight_experience = models.PositiveIntegerField(default=15)
    weight_location = models.PositiveIntegerField(default=10)
    weight_salary = models.PositiveIntegerField(default=5)

    search_schedule = models.CharField(max_length=24, choices=SCHEDULE_CHOICES, default="every_6h")
    auto_discover_on_upload = models.BooleanField(default=True)
    auto_submit_when_confident = models.BooleanField(default=True)
    browser_engine = models.CharField(max_length=20, choices=BROWSER_ENGINE_CHOICES, default="playwright")
    ai_provider = models.CharField(max_length=24, choices=AI_PROVIDER_CHOICES, default="local")
    allow_external_ai = models.BooleanField(default=False)
    dark_mode = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "accounts_user_preference"

    def get_weights_dict(self) -> dict[str, int]:
        return {
            "technical": self.weight_technical,
            "role": self.weight_role,
            "education": self.weight_education,
            "experience": self.weight_experience,
            "location": self.weight_location,
            "salary": self.weight_salary,
        }
