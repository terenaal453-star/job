import json
import time

from django.http import FileResponse, HttpResponse, StreamingHttpResponse
from django.shortcuts import get_object_or_404
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.jobs.models import Job
from .excel import generate_application_workbook
from .models import Application
from .serializers import ApplicationSerializer
from .services import confirm_submit_application, initiate_or_resume_application, supply_answers_and_resume


class ApplicationListView(generics.ListAPIView):
    serializer_class = ApplicationSerializer
    filterset_fields = ["status", "adapter_used"]
    search_fields = ["job__title", "job__company__name"]

    def get_queryset(self):
        return (
            Application.objects.filter(user=self.request.user)
            .select_related("job", "job__company", "resume", "resume_version")
            .prefetch_related("answers", "logs")
        )


class ApplicationDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = ApplicationSerializer

    def get_queryset(self):
        return (
            Application.objects.filter(user=self.request.user)
            .select_related("job", "job__company", "resume", "resume_version")
            .prefetch_related("answers", "logs")
        )

    def perform_update(self, serializer):
        obj = serializer.save()
        generate_application_workbook(self.request.user)
        return obj


class ApplicationLiveStatusView(APIView):
    def get(self, request, pk):
        from apps.browser_automation.live_preview import get_live_state

        app = get_object_or_404(
            Application.objects.select_related("job", "job__company", "resume", "resume_version")
            .prefetch_related("answers", "logs"),
            pk=pk,
            user=request.user,
        )
        since_seq_raw = request.query_params.get("since_seq")
        since_seq = int(since_seq_raw) if (since_seq_raw and since_seq_raw.isdigit()) else None
        include_frame = request.query_params.get("include_frame", "1") != "0"

        live = get_live_state(
            str(app.id),
            owner_id=str(request.user.id),
            since_seq=since_seq,
            include_frame=include_frame,
        )
        if live.get("frame_seq"):
            live["frame_url"] = f"/api/v1/applications/{app.id}/live/frame/?seq={live['frame_seq']}"
        return Response(
            {
                "live": live,
                "application": ApplicationSerializer(app).data,
            }
        )


class ApplicationLiveFrameView(APIView):
    """Serve owner-scoped binary JPEG viewport frame with ETag caching (zero base64 bloat)."""

    def get(self, request, pk):
        from apps.browser_automation.live_preview import get_frame_bytes

        app = get_object_or_404(Application.objects.only("id", "user_id"), pk=pk, user=request.user)
        jpeg_bytes, etag_hash, _ = get_frame_bytes(str(app.id), owner_id=str(request.user.id))
        if not jpeg_bytes:
            return Response(status=status.HTTP_204_NO_CONTENT)
        etag = f'"{etag_hash}"'
        if request.META.get("HTTP_IF_NONE_MATCH") == etag:
            return HttpResponse(status=304)
        resp = HttpResponse(jpeg_bytes, content_type="image/jpeg")
        resp["ETag"] = etag
        resp["Cache-Control"] = "private, no-cache"
        resp["X-Content-Type-Options"] = "nosniff"
        return resp


class ApplicationLiveEventsView(APIView):
    """
    Owner-scoped Server-Sent Events (SSE) stream delivering instant stage & field-verification
    updates without overlapping polling requests or oversized screenshot payloads.
    """

    def get(self, request, pk):
        from apps.browser_automation.live_preview import TERMINAL_STATUSES, get_live_state, wait_for_next_event

        app = get_object_or_404(Application.objects.only("id", "user_id", "status"), pk=pk, user=request.user)
        app_id = str(app.id)
        owner_id = str(request.user.id)

        def stream():
            initial = get_live_state(app_id, owner_id=owner_id, include_frame=False)
            if initial.get("frame_seq"):
                initial["frame_url"] = f"/api/v1/applications/{app_id}/live/frame/?seq={initial['frame_seq']}"
            yield f"event: snapshot\ndata: {json.dumps(initial)}\n\n"

            last_ver = int(initial.get("event_version") or 0)
            if initial.get("status") in TERMINAL_STATUSES or app.status in TERMINAL_STATUSES:
                yield "event: done\ndata: {}\n\n"
                return

            deadline = time.time() + 180.0  # bounded stream lifetime
            while time.time() < deadline:
                changed, payload = wait_for_next_event(app_id, owner_id, last_ver, timeout_s=10.0)
                if not changed:
                    yield ": keepalive\n\n"
                    continue
                last_ver = int(payload.get("event_version") or last_ver)
                yield f"event: update\ndata: {json.dumps(payload)}\n\n"
                if payload.get("status") in TERMINAL_STATUSES:
                    yield "event: done\ndata: {}\n\n"
                    return

            yield "event: done\ndata: {}\n\n"

        resp = StreamingHttpResponse(stream(), content_type="text/event-stream")
        resp["Cache-Control"] = "no-cache, no-store"
        resp["X-Accel-Buffering"] = "no"
        resp["X-Content-Type-Options"] = "nosniff"
        return resp


class ApplyToJobView(APIView):
    throttle_scope = "apply"

    def post(self, request):
        job_id = request.data.get("job_id")
        if not job_id:
            return Response({"detail": "job_id is required."}, status=status.HTTP_400_BAD_REQUEST)
        job = get_object_or_404(Job, pk=job_id)
        async_param = request.data.get("async_mode")
        async_mode = None if async_param is None else str(async_param).lower() != "false"
        mode = str(request.data.get("mode") or "preview").lower()
        if mode not in {"apply", "preview", "submit"}:
            mode = "preview"
        app, code = initiate_or_resume_application(
            user=request.user,
            job=job,
            resume_id=request.data.get("resume_id"),
            resume_version_id=request.data.get("resume_version_id"),
            extra_answers=request.data.get("extra_answers"),
            skip_live_precheck=bool(request.data.get("skip_live_precheck", False)),
            async_mode=async_mode,
            mode=mode,
            engine_override=request.data.get("browser_engine"),
            request=request,
        )
        return Response(ApplicationSerializer(app).data, status=code)


class ConfirmSubmitApplicationView(APIView):
    throttle_scope = "apply"

    def post(self, request, pk):
        app = get_object_or_404(Application, pk=pk, user=request.user)
        edited = request.data.get("edited_answers")
        app, code = confirm_submit_application(
            user=request.user,
            application=app,
            edited_answers=edited if isinstance(edited, dict) else None,
            engine_override=request.data.get("browser_engine"),
            request=request,
        )
        return Response(ApplicationSerializer(app).data, status=code)


class SubmitApplicationAnswersView(APIView):
    throttle_scope = "apply"

    def post(self, request, pk):
        app = get_object_or_404(Application, pk=pk, user=request.user)
        answers = request.data.get("answers")
        if not isinstance(answers, list) or not answers:
            return Response({"detail": "answers list is required."}, status=status.HTTP_400_BAD_REQUEST)
        app, code = supply_answers_and_resume(
            user=request.user,
            application=app,
            answers_list=answers,
            request=request,
        )
        return Response(ApplicationSerializer(app).data, status=code)


class ExcelWorkbookDownloadView(APIView):
    def get(self, request):
        wb_path = generate_application_workbook(request.user)
        resp = FileResponse(
            open(wb_path, "rb"),
            as_attachment=True,
            filename="jobpilot_application_tracker.xlsx",
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        resp["X-Content-Type-Options"] = "nosniff"
        return resp


class ExcelWorkbookRefreshView(APIView):
    def post(self, request):
        wb_path = generate_application_workbook(request.user)
        return Response({"refreshed": True, "filename": wb_path.name, "size_bytes": wb_path.stat().st_size})
