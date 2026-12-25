from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView

from .connectors import run_broad_discovery
from .models import JobSource
from .registry import ensure_job_sources
from .serializers import JobSourceSerializer


class JobSourceListView(generics.ListAPIView):
    serializer_class = JobSourceSerializer

    def get_queryset(self):
        ensure_job_sources()
        return JobSource.objects.all()


class JobSourceToggleView(APIView):
    def patch(self, request, pk):
        src = generics.get_object_or_404(JobSource, pk=pk)
        if "is_enabled" in request.data:
            src.is_enabled = bool(request.data["is_enabled"])
            src.save(update_fields=["is_enabled", "updated_at"])
        return Response(JobSourceSerializer(src).data)


class TriggerDiscoveryView(APIView):
    def post(self, request):
        from apps.matching.services import match_jobs_for_user

        report = run_broad_discovery(request.user)
        matched = match_jobs_for_user(request.user)
        report["matched_jobs_updated"] = matched
        return Response(report, status=status.HTTP_200_OK)
