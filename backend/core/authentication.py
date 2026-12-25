from django.conf import settings
from django.contrib.auth import get_user_model
from rest_framework import authentication


DEFAULT_LOCAL_USERNAME = "jobpilot_local"
DEFAULT_LOCAL_EMAIL = "local@jobpilot.local"


def get_or_create_local_user():
    User = get_user_model()
    user, _ = User.objects.get_or_create(
        username=DEFAULT_LOCAL_USERNAME,
        defaults={
            "email": DEFAULT_LOCAL_EMAIL,
            "full_name": "Local Candidate",
        },
    )
    return user


class LocalDefaultUserAuthentication(authentication.BaseAuthentication):
    """
    Used only when AUTH_REQUIRED=False (local testing / direct workspace access).
    Maps unauthenticated requests to a persistent local workspace user so all
    JobPilot features (resume upload, discovery, matching, memory, apply, Excel)
    work directly without a Sign In / Sign Up gate.
    """

    def authenticate(self, request):
        if getattr(settings, "AUTH_REQUIRED", True):
            return None
        return (get_or_create_local_user(), None)
