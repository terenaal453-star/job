from rest_framework import serializers
from .models import JobSource


class JobSourceSerializer(serializers.ModelSerializer):
    class Meta:
        model = JobSource
        exclude = ("owner",)
        read_only_fields = ("id", "last_run_at", "last_error", "total_jobs_discovered", "created_at", "updated_at")
