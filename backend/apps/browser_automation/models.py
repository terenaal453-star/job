import uuid
from django.conf import settings
from django.db import models


class BrowserSessionReference(models.Model):
    """
    Stores references to user-controlled Playwright browser storage_state files
    for authenticated portal sessions. NEVER stores plaintext passwords or OTPs.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="browser_sessions"
    )
    domain = models.CharField(max_length=200, db_index=True)
    portal_code = models.CharField(max_length=64, blank=True)
    storage_state_path = models.CharField(max_length=500)
    is_authenticated = models.BooleanField(default=False)
    last_verified_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "browser_session_reference"
        unique_together = [("user", "domain")]
