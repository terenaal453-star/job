from rest_framework import serializers
from .models import Company


class CompanySerializer(serializers.ModelSerializer):
    class Meta:
        model = Company
        fields = (
            "id",
            "name",
            "slug",
            "website",
            "careers_url",
            "ats_platform",
            "ats_board_token",
            "industry",
            "company_type",
            "locations",
            "hires_freshers",
            "connector_status",
            "last_checked_at",
            "last_error",
            "available_jobs_count",
            "application_method",
            "created_at",
        )
        read_only_fields = (
            "id",
            "slug",
            "connector_status",
            "last_checked_at",
            "last_error",
            "available_jobs_count",
            "created_at",
        )
