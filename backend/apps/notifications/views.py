from rest_framework import generics, serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import AutomationRun, AutomationTask, Notification
from .services import dispatch_user_discovery, ensure_default_tasks


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        exclude = ("user",)
        read_only_fields = ("id", "created_at")


class AutomationTaskSerializer(serializers.ModelSerializer):
    class Meta:
        model = AutomationTask
        fields = "__all__"
        read_only_fields = ("id", "user", "last_run_at", "next_run_at", "created_at", "updated_at")


class AutomationRunSerializer(serializers.ModelSerializer):
    class Meta:
        model = AutomationRun
        exclude = ("user",)
        read_only_fields = ("id", "task", "trigger", "status", "new_jobs_found", "matches_updated", "sources_checked", "error_summary", "started_at", "finished_at")


class NotificationListView(generics.ListAPIView):
    serializer_class = NotificationSerializer

    def get_queryset(self):
        return Notification.objects.filter(user=self.request.user)


class NotificationMarkReadView(APIView):
    def post(self, request, pk=None):
        if pk:
            Notification.objects.filter(user=request.user, pk=pk).update(is_read=True)
        else:
            Notification.objects.filter(user=request.user, is_read=False).update(is_read=True)
        return Response({"ok": True})


class AutomationTaskListCreateView(generics.ListCreateAPIView):
    serializer_class = AutomationTaskSerializer

    def get_queryset(self):
        ensure_default_tasks(self.request.user)
        return AutomationTask.objects.filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class AutomationTaskDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = AutomationTaskSerializer

    def get_queryset(self):
        return AutomationTask.objects.filter(user=self.request.user)


class AutomationRunListView(generics.ListAPIView):
    serializer_class = AutomationRunSerializer

    def get_queryset(self):
        return AutomationRun.objects.filter(user=self.request.user)[:50]


class AutomationTriggerView(APIView):
    def post(self, request):
        sync = str(request.data.get("sync", "true")).lower() == "true"
        result_status = dispatch_user_discovery(request.user, trigger="manual", sync=sync)
        latest = AutomationRun.objects.filter(user=request.user).first()
        return Response(
            {
                "dispatch_status": result_status,
                "latest_run": AutomationRunSerializer(latest).data if latest else None,
            }
        )
