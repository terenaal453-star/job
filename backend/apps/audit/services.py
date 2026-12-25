from core.security import redact_secrets
from .models import AuditLog


def _get_client_ip(request):
    if not request:
        return None
    xff = request.META.get("HTTP_X_FORWARDED_FOR")
    if xff:
        return xff.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def log_audit(user, action: str, resource_type: str, resource_id: str = "", details: dict | None = None, request=None):
    safe_details = redact_secrets(details or {})
    return AuditLog.objects.create(
        user=user if getattr(user, "is_authenticated", False) else None,
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id or "")[:120],
        details=safe_details,
        ip_address=_get_client_ip(request),
    )
