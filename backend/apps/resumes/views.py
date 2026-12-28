import os
from pathlib import Path
from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from rest_framework import generics, status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.services import log_audit
from apps.candidates.serializers import CandidateProfileDetailSerializer
from core.security import validate_resume_upload
from .models import Resume, ResumeVersion
from .serializers import ResumeSerializer, ResumeVersionSerializer
from .services import generate_tailored_resume_version, ingest_resume_to_profile


class ResumeListView(generics.ListAPIView):
    serializer_class = ResumeSerializer

    def get_queryset(self):
        return Resume.objects.filter(user=self.request.user, is_active=True)


class ResumeUploadView(APIView):
    parser_classes = [MultiPartParser, FormParser]
    throttle_scope = "upload"

    def post(self, request):
        uploaded = request.FILES.get("file")
        try:
            meta = validate_resume_upload(uploaded)
        except DjangoValidationError as exc:
            return Response({"detail": exc.messages[0]}, status=status.HTTP_400_BAD_REQUEST)

        role_tag = request.data.get("role_tag", "general_fresher")
        title = (request.data.get("title") or Path(meta["filename"]).stem)[:200]
        is_default_raw = str(request.data.get("is_default", "")).lower()
        has_existing = Resume.objects.filter(user=request.user, is_active=True).exists()
        is_default = (not has_existing) or (is_default_raw in {"1", "true", "yes"})
        replace_resume_id = request.data.get("replace_resume_id")

        if is_default:
            Resume.objects.filter(user=request.user).update(is_default=False)

        if replace_resume_id:
            old = Resume.objects.filter(id=replace_resume_id, user=request.user).first()
            if old:
                old.is_active = False
                old.is_default = False
                old.save(update_fields=["is_active", "is_default"])

        resume = Resume.objects.create(
            user=request.user,
            title=title,
            role_tag=role_tag,
            file=uploaded,
            original_filename=meta["filename"],
            file_format=meta["extension"],
            file_size_bytes=meta["size_bytes"],
            sha256=meta["sha256"],
            is_default=is_default,
        )

        preserve_verified = str(request.data.get("preserve_verified", "true")).lower() != "false"
        profile = ingest_resume_to_profile(resume, preserve_verified=preserve_verified)

        log_audit(
            request.user,
            "resume.upload",
            "Resume",
            str(resume.id),
            {"filename": meta["filename"], "role_tag": role_tag, "preserve_verified": preserve_verified},
            request=request,
        )

        trigger_discovery = str(request.data.get("trigger_discovery", "true")).lower() != "false"
        prefs = getattr(request.user, "preferences", None)
        discovery_status = "skipped"
        if trigger_discovery and (not prefs or prefs.auto_discover_on_upload):
            from apps.notifications.services import dispatch_user_discovery

            sync_disc = str(request.data.get("sync_discovery", "false")).lower() == "true"
            discovery_status = dispatch_user_discovery(request.user, trigger="resume_upload", sync=sync_disc)

        return Response(
            {
                "resume": ResumeSerializer(resume).data,
                "profile": CandidateProfileDetailSerializer(profile).data,
                "discovery_status": discovery_status,
            },
            status=status.HTTP_201_CREATED,
        )


class ResumeDetailView(APIView):
    def get(self, request, pk):
        resume = get_object_or_404(Resume, pk=pk, user=request.user)
        return Response(ResumeSerializer(resume).data)

    def patch(self, request, pk):
        resume = get_object_or_404(Resume, pk=pk, user=request.user)
        if "title" in request.data:
            resume.title = str(request.data["title"])[:200]
        if "role_tag" in request.data:
            resume.role_tag = request.data["role_tag"]
        if request.data.get("is_default"):
            Resume.objects.filter(user=request.user).update(is_default=False)
            resume.is_default = True
        resume.save()
        return Response(ResumeSerializer(resume).data)

    def delete(self, request, pk):
        resume = get_object_or_404(Resume, pk=pk, user=request.user)
        file_path = Path(resume.file.path) if resume.file else None
        resume.delete()
        if file_path and file_path.exists():
            file_path.unlink(missing_ok=True)
        log_audit(request.user, "resume.delete", "Resume", str(pk), request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ResumeReparseView(APIView):
    def post(self, request, pk):
        resume = get_object_or_404(Resume, pk=pk, user=request.user)
        preserve_verified = str(request.data.get("preserve_verified", "true")).lower() != "false"
        profile = ingest_resume_to_profile(resume, preserve_verified=preserve_verified)
        return Response(
            {
                "resume": ResumeSerializer(resume).data,
                "profile": CandidateProfileDetailSerializer(profile).data,
            }
        )


class ResumeDownloadView(APIView):
    def get(self, request, pk):
        resume = get_object_or_404(Resume, pk=pk, user=request.user)
        if not resume.file:
            return Response({"detail": "Resume file missing."}, status=status.HTTP_404_NOT_FOUND)
        media_root = Path(settings.MEDIA_ROOT).resolve()
        file_path = Path(resume.file.path).resolve()
        if not file_path.is_relative_to(media_root) or not file_path.exists():
            return Response({"detail": "Resume file missing."}, status=status.HTTP_404_NOT_FOUND)
        resp = FileResponse(
            open(file_path, "rb"),
            as_attachment=True,
            filename=os.path.basename(resume.original_filename) or "resume",
        )
        resp["X-Content-Type-Options"] = "nosniff"
        return resp


class TailorResumeView(APIView):
    def post(self, request, pk):
        resume = get_object_or_404(Resume, pk=pk, user=request.user)
        job_id = request.data.get("job_id")
        job = None
        if job_id:
            from apps.jobs.models import Job

            job = get_object_or_404(Job, pk=job_id)
        role_tag = request.data.get("role_tag", resume.role_tag)
        version_name = request.data.get("version_name", "")
        rv = generate_tailored_resume_version(
            request.user,
            base_resume=resume,
            job=job,
            role_tag=role_tag,
            version_name=version_name,
        )
        log_audit(request.user, "resume.tailor", "ResumeVersion", str(rv.id), request=request)
        return Response(ResumeVersionSerializer(rv).data, status=status.HTTP_201_CREATED)


class ResumeVersionDownloadView(APIView):
    def get(self, request, pk):
        rv = get_object_or_404(ResumeVersion, pk=pk, user=request.user)
        if not rv.file:
            return Response({"detail": "Resume version file missing."}, status=status.HTTP_404_NOT_FOUND)
        media_root = Path(settings.MEDIA_ROOT).resolve()
        file_path = Path(rv.file.path).resolve()
        if not file_path.is_relative_to(media_root) or not file_path.exists():
            return Response({"detail": "Resume version file missing."}, status=status.HTTP_404_NOT_FOUND)
        resp = FileResponse(
            open(file_path, "rb"),
            as_attachment=True,
            filename=os.path.basename(rv.file.name) or "resume_version",
        )
        resp["X-Content-Type-Options"] = "nosniff"
        return resp
