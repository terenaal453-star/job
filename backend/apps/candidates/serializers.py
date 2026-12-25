from rest_framework import serializers
from apps.skills.services import normalize_skill
from .models import (
    CandidateProfile,
    Certification,
    Education,
    Experience,
    Project,
    Skill,
)


class EducationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Education
        exclude = ("profile",)


class SkillSerializer(serializers.ModelSerializer):
    canonical_name = serializers.CharField(required=False, allow_blank=True)

    class Meta:
        model = Skill
        exclude = ("profile",)

    def validate(self, attrs):
        name = attrs.get("name", getattr(self.instance, "name", ""))
        if name and not attrs.get("canonical_name"):
            canonical, cat = normalize_skill(name)
            attrs["canonical_name"] = canonical or name
            if not attrs.get("category") or attrs.get("category") == "other":
                attrs["category"] = cat
        return attrs


class ProjectSerializer(serializers.ModelSerializer):
    class Meta:
        model = Project
        exclude = ("profile",)


class ExperienceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Experience
        exclude = ("profile",)


class CertificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Certification
        exclude = ("profile",)


class CandidateProfileDetailSerializer(serializers.ModelSerializer):
    educations = EducationSerializer(many=True, read_only=True)
    skills = SkillSerializer(many=True, read_only=True)
    projects = ProjectSerializer(many=True, read_only=True)
    experiences = ExperienceSerializer(many=True, read_only=True)
    certifications = CertificationSerializer(many=True, read_only=True)

    class Meta:
        model = CandidateProfile
        exclude = ("user", "embedding_vector")
        read_only_fields = ("id", "total_experience_years", "created_at", "updated_at")


class CandidateProfileUpdateSerializer(serializers.Serializer):
    fields = serializers.DictField(required=False)
    verify_fields = serializers.ListField(child=serializers.CharField(), required=False)
