from django.contrib import admin
from django.db import connection
from django.http import JsonResponse
from django.urls import include, path

from apps.applications import mock_ats


def health_check(request):
    import os
    import platform
    from django.conf import settings

    db_ok = True
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except Exception:
        db_ok = False

    data_writable = os.access(settings.MEDIA_ROOT, os.W_OK)
    browser_ok = False
    try:
        from apps.browser_automation.browser_manager import find_preferred_chromium

        browser_ok = bool(find_preferred_chromium())
    except Exception:
        browser_ok = False

    return JsonResponse(
        {
            "status": "ok" if db_ok else "degraded",
            "database": db_ok,
            "data_dir_writable": data_writable,
            "browser_available": browser_ok,
            "platform": platform.system().lower(),
            "service": "jobpilot-backend",
        },
        status=200 if db_ok else 503,
    )


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/health/", health_check, name="health"),
    path("api/v1/auth/", include("apps.accounts.urls")),
    path("api/v1/candidates/", include("apps.candidates.urls")),
    path("api/v1/resumes/", include("apps.resumes.urls")),
    path("api/v1/companies/", include("apps.companies.urls")),
    path("api/v1/sources/", include("apps.job_sources.urls")),
    path("api/v1/jobs/", include("apps.jobs.urls")),
    path("api/v1/matching/", include("apps.matching.urls")),
    path("api/v1/ai/", include("apps.ai_services.urls")),
    path("api/v1/memory/", include("apps.candidate_memory.urls")),
    path("api/v1/applications/", include("apps.applications.urls")),
    path("api/v1/browser/", include("apps.browser_automation.urls")),
    path("api/v1/notifications/", include("apps.notifications.urls")),
    path("api/v1/analytics/", include("apps.analytics.urls")),
    path("api/v1/audit/", include("apps.audit.urls")),
    # Built-in mock ATS routes for local Playwright testing (never submits to real employers)
    path("mock-ats/captcha/", mock_ats.mock_ats_captcha, name="mock-ats-captcha"),
    path("mock-ats/uncertain/", mock_ats.mock_ats_uncertain, name="mock-ats-uncertain"),
    path("mock-ats/uncertain-done/", mock_ats.mock_ats_uncertain_done, name="mock-ats-uncertain-done"),
    path("mock-ats/<slug:slug>/", mock_ats.mock_ats_step1, name="mock-ats-step1"),
    path("mock-ats/<slug:slug>/step2/", mock_ats.mock_ats_step2, name="mock-ats-step2"),
    path("mock-ats/<slug:slug>/submit/", mock_ats.mock_ats_submit, name="mock-ats-submit"),
]
