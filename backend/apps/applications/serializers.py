from rest_framework import serializers
from .models import Application, ApplicationAnswer, ApplicationLog


class ApplicationAnswerSerializer(serializers.ModelSerializer):
    class Meta:
        model = ApplicationAnswer
        fields = ("id", "field_key", "question_text", "answer_text", "field_type", "source", "created_at")


class ApplicationLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = ApplicationLog
        fields = ("id", "step", "level", "message", "details", "created_at")


class ApplicationSerializer(serializers.ModelSerializer):
    job_title = serializers.CharField(source="job.title", read_only=True)
    company_name = serializers.CharField(source="job.company.name", read_only=True)
    job_location = serializers.CharField(source="job.location", read_only=True)
    job_apply_url = serializers.CharField(source="job.apply_url", read_only=True)
    job_source = serializers.CharField(source="job.source_code", read_only=True)
    job_ats = serializers.CharField(source="job.ats_platform", read_only=True)
    resume_title = serializers.SerializerMethodField()
    answers = ApplicationAnswerSerializer(many=True, read_only=True)
    logs = ApplicationLogSerializer(many=True, read_only=True)

    class Meta:
        model = Application
        fields = (
            "id",
            "job",
            "job_title",
            "company_name",
            "job_location",
            "job_apply_url",
            "job_source",
            "job_ats",
            "resume",
            "resume_version",
            "resume_title",
            "status",
            "adapter_used",
            "match_score",
            "started_at",
            "completed_at",
            "submitted_at",
            "confirmation_reference",
            "submission_evidence",
            "error_message",
            "pause_reason",
            "missing_questions",
            "supplied_answers",
            "handoff_payload",
            "interview_date",
            "interview_notes",
            "notes",
            "answers",
            "logs",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "job",
            "adapter_used",
            "match_score",
            "started_at",
            "completed_at",
            "submitted_at",
            "confirmation_reference",
            "submission_evidence",
            "missing_questions",
            "handoff_payload",
            "created_at",
            "updated_at",
        )

    def get_resume_title(self, obj):
        if obj.resume_version:
            return obj.resume_version.version_name
        if obj.resume:
            return obj.resume.title
        return ""
