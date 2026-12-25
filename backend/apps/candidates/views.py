from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.services import log_audit
from .models import (
    CandidateProfile,
    Certification,
    Education,
    Experience,
    Project,
    Skill,
)
from .serializers import (
    CandidateProfileDetailSerializer,
    CertificationSerializer,
    EducationSerializer,
    ExperienceSerializer,
    ProjectSerializer,
    SkillSerializer,
)

EDITABLE_PROFILE_FIELDS = {
    "full_name",
    "email",
    "phone",
    "location",
    "summary",
    "college_university",
    "degree",
    "branch",
    "graduation_year",
    "cgpa_or_percentage",
    "portfolio_links",
    "achievements",
    "publications",
}


def recalculate_experience_years(profile: CandidateProfile):
    total_months = sum(exp.duration_months or 0 for exp in profile.experiences.all())
    profile.total_experience_years = round(total_months / 12.0, 2)
    profile.save(update_fields=["total_experience_years", "updated_at"])


class CandidateProfileView(APIView):
    def get(self, request):
        profile, _ = CandidateProfile.objects.get_or_create(user=request.user)
        return Response(CandidateProfileDetailSerializer(profile).data)

    def patch(self, request):
        profile, _ = CandidateProfile.objects.get_or_create(user=request.user)
        updated_fields = []
        for field_name in EDITABLE_PROFILE_FIELDS:
            if field_name in request.data:
                profile.mark_field_verified(
                    field_name,
                    new_value=request.data[field_name],
                    corrected=True,
                )
                updated_fields.append(field_name)

        for field_name in request.data.get("verify_fields", []):
            if field_name in EDITABLE_PROFILE_FIELDS:
                profile.mark_field_verified(field_name, corrected=False)
                updated_fields.append(field_name)

        profile.save()
        log_audit(
            request.user,
            "profile.update",
            "CandidateProfile",
            str(profile.id),
            {"fields": list(set(updated_fields))},
            request=request,
        )
        return Response(CandidateProfileDetailSerializer(profile).data)


class _ProfileSubResourceMixin:
    def get_profile(self):
        profile, _ = CandidateProfile.objects.get_or_create(user=self.request.user)
        return profile

    def get_queryset(self):
        return self.model.objects.filter(profile=self.get_profile())

    def perform_create(self, serializer):
        obj = serializer.save(
            profile=self.get_profile(),
            source="candidate_manual",
            confidence=1.0,
            verification_status="verified",
        )
        if self.model is Experience:
            recalculate_experience_years(self.get_profile())
        return obj

    def perform_update(self, serializer):
        obj = serializer.save(
            verification_status=self.request.data.get("verification_status", "corrected"),
            confidence=1.0,
        )
        if self.model is Experience:
            recalculate_experience_years(self.get_profile())
        return obj

    def perform_destroy(self, instance):
        profile = self.get_profile()
        instance.delete()
        if self.model is Experience:
            recalculate_experience_years(profile)


class EducationListCreateView(_ProfileSubResourceMixin, generics.ListCreateAPIView):
    model = Education
    serializer_class = EducationSerializer


class EducationDetailView(_ProfileSubResourceMixin, generics.RetrieveUpdateDestroyAPIView):
    model = Education
    serializer_class = EducationSerializer


class SkillListCreateView(_ProfileSubResourceMixin, generics.ListCreateAPIView):
    model = Skill
    serializer_class = SkillSerializer


class SkillDetailView(_ProfileSubResourceMixin, generics.RetrieveUpdateDestroyAPIView):
    model = Skill
    serializer_class = SkillSerializer


class ProjectListCreateView(_ProfileSubResourceMixin, generics.ListCreateAPIView):
    model = Project
    serializer_class = ProjectSerializer


class ProjectDetailView(_ProfileSubResourceMixin, generics.RetrieveUpdateDestroyAPIView):
    model = Project
    serializer_class = ProjectSerializer


class ExperienceListCreateView(_ProfileSubResourceMixin, generics.ListCreateAPIView):
    model = Experience
    serializer_class = ExperienceSerializer


class ExperienceDetailView(_ProfileSubResourceMixin, generics.RetrieveUpdateDestroyAPIView):
    model = Experience
    serializer_class = ExperienceSerializer


class CertificationListCreateView(_ProfileSubResourceMixin, generics.ListCreateAPIView):
    model = Certification
    serializer_class = CertificationSerializer


class CertificationDetailView(_ProfileSubResourceMixin, generics.RetrieveUpdateDestroyAPIView):
    model = Certification
    serializer_class = CertificationSerializer
