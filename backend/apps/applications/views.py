from django.http import FileResponse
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
        live = get_live_state(str(app.id), owner_id=str(request.user.id))
        return Response(
            {
                "live": live,
                "application": ApplicationSerializer(app).data,
            }
        )


class ApplyToJobView(APIView):
    throttle_scope = "apply"

    def post(self, request):
        job_id = request.data.get("job_id")
        if not job_id:
            return Response({"detail": "job_id is required."}, status=status.HTTP_400_BAD_REQUEST)
        job = get_object_or_404(Job, pk=job_id)
        async_param = request.data.get("async_mode")
        async_mode = None if async_param is None else str(async_param).lower() != "false"
        mode = str(request.data.get("mode") or "apply").lower()
        if mode not in {"apply", "preview", "submit"}:
            mode = "apply"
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
