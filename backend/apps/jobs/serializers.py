from rest_framework import serializers
from apps.companies.serializers import CompanySerializer
from apps.matching.models import JobMatch
from .models import Job, SavedJob


class JobMatchSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = JobMatch
        fields = (
            "overall_score",
            "classification",
            "eligibility_status",
            "eligibility_warnings",
            "technical_score",
            "role_score",
            "education_score",
            "experience_score",
            "location_score",
            "salary_score",
            "confirmed_matching_skills",
            "partially_demonstrated_skills",
            "missing_skills",
            "mandatory_unmet",
            "experience_gap_text",
            "explanation",
            "recommended_resume_id",
        )


class JobListSerializer(serializers.ModelSerializer):
    company_name = serializers.CharField(source="company.name", read_only=True)
    company_industry = serializers.CharField(source="company.industry", read_only=True)
    match = serializers.SerializerMethodField()
    saved_state = serializers.SerializerMethodField()
    application_status = serializers.SerializerMethodField()
    application_id = serializers.SerializerMethodField()
    short_description = serializers.SerializerMethodField()

    class Meta:
        model = Job
        fields = (
            "id",
            "title",
            "company",
            "company_name",
            "company_industry",
            "location",
            "city",
            "country",
            "work_mode",
            "employment_type",
            "experience_level",
            "min_experience_years",
            "max_experience_years",
            "salary_text",
            "salary_min_lpa",
            "salary_max_lpa",
            "published_at",
            "discovered_at",
            "source_code",
            "ats_platform",
            "apply_url",
            "skills_required",
            "is_active",
            "short_description",
            "match",
            "saved_state",
            "application_status",
            "application_id",
        )

    def get_short_description(self, obj):
        desc = obj.description or ""
        return desc[:280] + ("..." if len(desc) > 280 else "")

    def get_match(self, obj):
        user = self.context.get("request").user if self.context.get("request") else None
        if not user or not user.is_authenticated:
            return None
        match_map = self.context.get("match_map")
        if match_map is not None:
            m = match_map.get(obj.id)
        else:
            m = obj.matches.filter(user=user).first()
        return JobMatchSummarySerializer(m).data if m else None

    def get_saved_state(self, obj):
        saved_map = self.context.get("saved_map")
        if saved_map is not None:
            return saved_map.get(obj.id)
        user = self.context.get("request").user if self.context.get("request") else None
        if not user or not user.is_authenticated:
            return None
        s = obj.saved_by_users.filter(user=user).first()
        return s.state if s else None

    def get_application_status(self, obj):
        app_map = self.context.get("app_map")
        if app_map is not None:
            app = app_map.get(obj.id)
            return app.status if app else None
        user = self.context.get("request").user if self.context.get("request") else None
        if not user or not user.is_authenticated:
            return None
        a = obj.applications.filter(user=user).first()
        return a.status if a else None

    def get_application_id(self, obj):
        app_map = self.context.get("app_map")
        if app_map is not None:
            app = app_map.get(obj.id)
            return str(app.id) if app else None
        user = self.context.get("request").user if self.context.get("request") else None
        if not user or not user.is_authenticated:
            return None
        a = obj.applications.filter(user=user).first()
        return str(a.id) if a else None


class JobDetailSerializer(JobListSerializer):
    company_detail = CompanySerializer(source="company", read_only=True)

    class Meta(JobListSerializer.Meta):
        fields = JobListSerializer.Meta.fields + ("description", "education_required", "company_detail")
