from django.db import models


class CanonicalSkill(models.Model):
    CATEGORY_CHOICES = [
        ("language", "Programming Language"),
        ("framework", "Framework / Library"),
        ("database", "Database"),
        ("cloud", "Cloud Platform"),
        ("devops", "DevOps / Infrastructure"),
        ("tool", "Development Tool"),
        ("ai_ml", "AI / ML / Data"),
        ("core_cs", "Core CS / Concepts"),
        ("other", "Other"),
    ]

    name = models.CharField(max_length=120, unique=True)
    slug = models.SlugField(max_length=140, unique=True)
    category = models.CharField(max_length=32, choices=CATEGORY_CHOICES, default="other")
    aliases = models.JSONField(default=list, blank=True)

    class Meta:
        db_table = "skills_canonical"
        ordering = ["name"]

    def __str__(self):
        return self.name
