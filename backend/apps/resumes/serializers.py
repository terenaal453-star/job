from rest_framework import serializers
from .models import Resume, ResumeVersion


class ResumeVersionSerializer(serializers.ModelSerializer):
    download_url = serializers.SerializerMethodField()

    class Meta:
        model = ResumeVersion
        fields = (
            "id",
            "base_resume",
            "target_job",
            "version_name",
            "role_tag",
            "tailored_summary",
            "highlighted_skills",
            "highlighted_projects",
            "is_tailored",
            "factual_integrity_verified",
            "download_url",
            "created_at",
        )
        read_only_fields = ("id", "factual_integrity_verified", "created_at")

    def get_download_url(self, obj):
        if obj.file:
            return f"/api/v1/resumes/versions/{obj.id}/download/"
        return None


class ResumeSerializer(serializers.ModelSerializer):
    versions = ResumeVersionSerializer(many=True, read_only=True)
    download_url = serializers.SerializerMethodField()

    class Meta:
        model = Resume
        fields = (
            "id",
            "title",
            "role_tag",
            "original_filename",
            "file_format",
            "file_size_bytes",
            "sha256",
            "parsed_payload",
            "parse_warnings",
            "is_default",
            "is_active",
            "download_url",
            "versions",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "original_filename",
            "file_format",
            "file_size_bytes",
            "sha256",
            "parsed_payload",
            "parse_warnings",
            "created_at",
            "updated_at",
        )

    def get_download_url(self, obj):
        return f"/api/v1/resumes/{obj.id}/download/"
