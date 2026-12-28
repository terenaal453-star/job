import json
import re
from pathlib import Path
from urllib.parse import urlparse

from django.conf import settings
from django.utils import timezone
from rest_framework import generics, serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.services import log_audit
from .models import BrowserSessionReference

SAFE_DOMAIN_RE = re.compile(r"^[a-z0-9][a-z0-9.-]{0,120}(:\d{1,5})?$")
SAFE_PORTAL_CODE_RE = re.compile(r"^[a-z0-9_-]{1,64}$")
BLOCKED_META_HOSTS = {"169.254.169.254", "metadata.google.internal", "metadata.internal"}


def _validate_safe_external_url(url: str) -> bool:
    if not url or not url.startswith(("http://", "https://")):
        return False
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if not host or host in BLOCKED_META_HOSTS:
        return False
    return True


class BrowserSessionReferenceSerializer(serializers.ModelSerializer):
    class Meta:
        model = BrowserSessionReference
        fields = ("id", "domain", "portal_code", "is_authenticated", "last_verified_at", "expires_at", "notes", "updated_at")
        read_only_fields = ("id", "updated_at")


class BrowserSessionListCreateView(generics.ListCreateAPIView):
    serializer_class = BrowserSessionReferenceSerializer

    def get_queryset(self):
        return BrowserSessionReference.objects.filter(user=self.request.user).order_by("-updated_at")

    def create(self, request, *args, **kwargs):
        domain = (request.data.get("domain") or "").strip().lower()
        portal_code = (request.data.get("portal_code") or "").strip().lower()
        if not domain or not SAFE_DOMAIN_RE.match(domain) or ".." in domain:
            return Response({"detail": "A valid domain name is required."}, status=status.HTTP_400_BAD_REQUEST)
        if portal_code and not SAFE_PORTAL_CODE_RE.match(portal_code):
            return Response({"detail": "Invalid portal_code."}, status=status.HTTP_400_BAD_REQUEST)

        user_dir = (Path(settings.BROWSER_PROFILE_ROOT) / str(request.user.id)).resolve()
        user_dir.mkdir(parents=True, exist_ok=True)
        safe_filename = f"{re.sub(r'[^a-z0-9._-]+', '_', domain)}_storage_state.json"
        state_path = (user_dir / safe_filename).resolve()
        if not state_path.is_relative_to(user_dir):
            return Response({"detail": "Invalid storage path."}, status=status.HTTP_400_BAD_REQUEST)

        storage_state = request.data.get("storage_state")
        if storage_state is not None:
            if not isinstance(storage_state, dict):
                return Response({"detail": "storage_state must be a JSON object."}, status=status.HTTP_400_BAD_REQUEST)
            encoded = json.dumps(storage_state)
            if len(encoded) > 1_000_000:
                return Response({"detail": "storage_state exceeds maximum allowed size (1 MB)."}, status=status.HTTP_400_BAD_REQUEST)
            state_path.write_text(encoded, encoding="utf-8")

        obj, _ = BrowserSessionReference.objects.update_or_create(
            user=request.user,
            domain=domain,
            defaults={
                "portal_code": portal_code,
                "storage_state_path": str(state_path),
                "is_authenticated": bool(request.data.get("is_authenticated", state_path.exists())),
                "last_verified_at": timezone.now() if state_path.exists() else None,
                "notes": str(request.data.get("notes", "User-controlled browser session reference (no credentials stored)."))[:500],
            },
        )
        log_audit(request.user, "browser_session.upsert", "BrowserSessionReference", str(obj.id), {"domain": domain}, request=request)
        return Response(BrowserSessionReferenceSerializer(obj).data, status=status.HTTP_201_CREATED)


class BrowserSessionDetailView(generics.DestroyAPIView):
    serializer_class = BrowserSessionReferenceSerializer

    def get_queryset(self):
        return BrowserSessionReference.objects.filter(user=self.request.user).order_by("-updated_at")

    def perform_destroy(self, instance):
        if instance.storage_state_path:
            user_dir = (Path(settings.BROWSER_PROFILE_ROOT) / str(self.request.user.id)).resolve()
            p = Path(instance.storage_state_path).resolve()
            if p.exists() and p.is_relative_to(user_dir):
                p.unlink(missing_ok=True)
        instance.delete()


class SeleniumStatusView(APIView):
    """Report Selenium browser availability and which portals have local user profiles."""

    def get(self, request):
        from .selenium_engine import get_selenium_status

        return Response(get_selenium_status(request.user))


class SeleniumScanUrlView(APIView):
    """Scan a JS-rendered company career page or user-authenticated portal page with Selenium."""

    def post(self, request):
        from .selenium_engine import scan_page_jobs_with_selenium

        url = (request.data.get("url") or "").strip()
        portal_code = (request.data.get("portal_code") or "company_careers").strip().lower()
        if not _validate_safe_external_url(url):
            return Response({"detail": "Please provide a valid public http:// or https:// URL."}, status=status.HTTP_400_BAD_REQUEST)
        if not SAFE_PORTAL_CODE_RE.match(portal_code):
            return Response({"detail": "Invalid portal_code."}, status=status.HTTP_400_BAD_REQUEST)
        res = scan_page_jobs_with_selenium(request.user, url, portal_code=portal_code)
        log_audit(request.user, "selenium.scan_url", "JobSource", portal_code, {"url": url, "found": res.get("found", 0)}, request=request)
        return Response(res)


class SeleniumOpenLoginView(APIView):
    """Launch a local visible browser window with the user's Selenium profile for manual sign-in."""

    def post(self, request):
        from .selenium_engine import launch_interactive_login_browser

        url = (request.data.get("url") or "").strip()
        portal_code = (request.data.get("portal_code") or "portal").strip().lower()
        if not _validate_safe_external_url(url):
            return Response({"detail": "Please provide a valid public http:// or https:// URL."}, status=status.HTTP_400_BAD_REQUEST)
        if not SAFE_PORTAL_CODE_RE.match(portal_code):
            return Response({"detail": "Invalid portal_code."}, status=status.HTTP_400_BAD_REQUEST)
        res = launch_interactive_login_browser(request.user, url, portal_code=portal_code)
        log_audit(request.user, "selenium.open_login", "BrowserSessionReference", portal_code, {"url": url}, request=request)
        return Response(res)


class BrowserStopManagedView(APIView):
    """Safely close ONLY a JobPilot-managed browser process owned by the requesting user."""

    def post(self, request):
        from .browser_manager import stop_managed_browser

        engine = (request.data.get("engine") or "selenium").strip().lower()
        portal_code = (request.data.get("portal_code") or "").strip().lower()
        if engine not in {"selenium", "playwright"} or not SAFE_PORTAL_CODE_RE.match(portal_code):
            return Response({"detail": "Valid engine and portal_code are required."}, status=status.HTTP_400_BAD_REQUEST)
        stopped = stop_managed_browser(engine, str(request.user.id), portal_code)
        log_audit(request.user, "browser.stop_managed", "BrowserSessionReference", portal_code, {"engine": engine, "stopped": stopped}, request=request)
        return Response({"stopped": stopped})
