import uuid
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
    email = models.EmailField(unique=True)
    full_name = models.CharField(max_length=200, blank=True)
    phone = models.CharField(max_length=40, blank=True)
    location = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    REQUIRED_FIELDS = ["email"]

    class Meta:
        db_table = "accounts_user"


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

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="preferences")
    # Editable candidate starting preferences (NEVER treated as verified resume facts)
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

    # Matching weights (configurable)
    weight_technical = models.PositiveIntegerField(default=30)
    weight_role = models.PositiveIntegerField(default=25)
    weight_education = models.PositiveIntegerField(default=15)
    weight_experience = models.PositiveIntegerField(default=15)
    weight_location = models.PositiveIntegerField(default=10)
    weight_salary = models.PositiveIntegerField(default=5)

    # Automation & AI policy
    search_schedule = models.CharField(max_length=24, choices=SCHEDULE_CHOICES, default="every_6h")
    auto_discover_on_upload = models.BooleanField(default=True)
    auto_submit_when_confident = models.BooleanField(default=True)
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
