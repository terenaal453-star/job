from pathlib import Path
from django.conf import settings
from django.utils import timezone
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework import serializers

from apps.audit.services import log_audit
from .models import BrowserSessionReference


class BrowserSessionReferenceSerializer(serializers.ModelSerializer):
    class Meta:
        model = BrowserSessionReference
        fields = ("id", "domain", "portal_code", "is_authenticated", "last_verified_at", "expires_at", "notes", "updated_at")
        read_only_fields = ("id", "updated_at")


class BrowserSessionListCreateView(generics.ListCreateAPIView):
    serializer_class = BrowserSessionReferenceSerializer

    def get_queryset(self):
        return BrowserSessionReference.objects.filter(user=self.request.user)

    def create(self, request, *args, **kwargs):
        domain = (request.data.get("domain") or "").strip().lower()
        portal_code = (request.data.get("portal_code") or "").strip().lower()
        if not domain:
            return Response({"detail": "domain is required."}, status=status.HTTP_400_BAD_REQUEST)

        user_dir = Path(settings.BROWSER_PROFILE_ROOT) / str(request.user.id)
        user_dir.mkdir(parents=True, exist_ok=True)
        state_path = user_dir / f"{domain.replace(':', '_')}_storage_state.json"
        if request.data.get("storage_state"):
            import json
            state_path.write_text(json.dumps(request.data["storage_state"]), encoding="utf-8")

        obj, _ = BrowserSessionReference.objects.update_or_create(
            user=request.user,
            domain=domain,
            defaults={
                "portal_code": portal_code,
                "storage_state_path": str(state_path),
                "is_authenticated": bool(request.data.get("is_authenticated", state_path.exists())),
                "last_verified_at": timezone.now() if state_path.exists() else None,
                "notes": request.data.get("notes", "User-controlled browser session reference (no credentials stored)."),
            },
        )
        log_audit(request.user, "browser_session.upsert", "BrowserSessionReference", str(obj.id), {"domain": domain}, request=request)
        return Response(BrowserSessionReferenceSerializer(obj).data, status=status.HTTP_201_CREATED)


class BrowserSessionDetailView(generics.DestroyAPIView):
    serializer_class = BrowserSessionReferenceSerializer

    def get_queryset(self):
        return BrowserSessionReference.objects.filter(user=self.request.user)

    def perform_destroy(self, instance):
        if instance.storage_state_path and Path(instance.storage_state_path).exists():
            Path(instance.storage_state_path).unlink(missing_ok=True)
        instance.delete()
