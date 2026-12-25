from rest_framework import serializers
from .models import AnswerVerification, CandidateMemory


class AnswerVerificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = AnswerVerification
        fields = ("id", "verified_by_user", "previous_answer", "confirmed_answer", "notes", "verified_at")


class CandidateMemorySerializer(serializers.ModelSerializer):
    verifications = AnswerVerificationSerializer(many=True, read_only=True)

    class Meta:
        model = CandidateMemory
        fields = (
            "id",
            "original_question",
            "normalized_question",
            "answer",
            "category",
            "source",
            "verification_status",
            "confidence",
            "last_confirmed_at",
            "reuse_permission",
            "is_sensitive",
            "application_history",
            "verifications",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "normalized_question", "application_history", "created_at", "updated_at")
