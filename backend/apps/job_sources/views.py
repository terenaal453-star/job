from django.db.models import Q
from django.utils.text import slugify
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
        return JobSource.objects.filter(Q(owner__isnull=True) | Q(owner=self.request.user))


class JobSourceToggleView(APIView):
    def patch(self, request, pk):
        src = generics.get_object_or_404(JobSource, pk=pk)
        if src.owner_id is None and not request.user.is_staff:
            return Response(
                {"detail": "Only administrators can enable or disable global job sources."},
                status=status.HTTP_403_FORBIDDEN,
            )
        if src.owner_id is not None and src.owner_id != request.user.id and not request.user.is_staff:
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)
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


class CustomPortalCreateView(APIView):
    """
    Add and permanently remember ANY custom job portal or website scoped strictly
    to the authenticated user (never overwrites global or another user's portals).
    """

    def post(self, request):
        name = (request.data.get("name") or "").strip()
        url = (request.data.get("url") or "").strip()
        requires_login = bool(request.data.get("requires_login", True))
        if not name or not url.startswith(("http://", "https://")):
            return Response(
                {"detail": "Please provide both a portal name and a valid http(s):// URL."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        base_code = (request.data.get("code") or slugify(name)).replace("-", "_")[:40] or "custom_portal"
        user_tag = str(request.user.id).replace("-", "")[:8]
        code = f"{base_code}_{user_tag}"

        existing = JobSource.objects.filter(owner=request.user, code=code).first()
        if existing:
            existing.name = name[:160]
            existing.official_docs_url = url[:500]
            existing.auth_required = requires_login
            existing.discovery_supported = True
            existing.form_detection_supported = True
            existing.form_filling_supported = True
            existing.is_enabled = True
            existing.known_limitations = f"Custom user-added portal ({url}). Log in once via Selenium to scan & assist applying."
            existing.save()
            return Response(JobSourceSerializer(existing).data, status=status.HTTP_200_OK)

        src = JobSource.objects.create(
            owner=request.user,
            code=code,
            name=name[:160],
            category="portal_assisted",
            automation_status="assisted_handoff",
            discovery_supported=True,
            job_details_supported=True,
            form_detection_supported=True,
            form_filling_supported=True,
            submission_supported=False,
            auth_required=requires_login,
            manual_intervention_required=True,
            official_docs_url=url[:500],
            known_limitations=f"Custom user-added portal ({url}). Log in once via Selenium to scan & assist applying.",
            is_enabled=True,
        )
        return Response(JobSourceSerializer(src).data, status=status.HTTP_201_CREATED)


class CustomPortalDeleteView(APIView):
    def delete(self, request, pk):
        src = generics.get_object_or_404(JobSource, pk=pk, owner=request.user)
        if not src.known_limitations.startswith("Custom user-added portal"):
            return Response({"detail": "Built-in sources cannot be deleted; disable them instead."}, status=status.HTTP_400_BAD_REQUEST)
        src.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
