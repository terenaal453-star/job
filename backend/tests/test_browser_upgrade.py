import hashlib
import json
import time
from pathlib import Path
from unittest.mock import patch

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from apps.applications.models import Application
from apps.browser_automation import browser_manager, field_verifier, live_preview
from apps.companies.models import Company
from apps.jobs.models import Job


def test_cross_platform_browser_detection_and_windows_paths(tmp_path):
    env_linux = browser_manager.get_browser_environment()
    assert env_linux["os"] in {"linux", "windows", "darwin"}
    assert "install_command" in env_linux
    assert "playwright_chromium_installed" in env_linux

    # Simulated native Windows 11 detection (no DISPLAY / WAYLAND_DISPLAY needed)
    fake_win_root = tmp_path / "ms-playwright" / "chromium-1200" / "chrome-win"
    fake_win_root.mkdir(parents=True)
    fake_exe = fake_win_root / "chrome.exe"
    fake_exe.write_bytes(b"MZ")

    with (
        patch.object(browser_manager, "is_windows", return_value=True),
        patch.object(browser_manager, "is_linux", return_value=False),
        patch.dict("os.environ", {"LOCALAPPDATA": str(tmp_path), "DISPLAY": "", "WAYLAND_DISPLAY": "", "SESSIONNAME": "Console"}, clear=False),
    ):
        assert browser_manager.interactive_display_available() is True
        assert "backend\\.venv\\Scripts\\python.exe -m playwright install chromium" == browser_manager.install_command_hint()
        detected = browser_manager.find_playwright_chromium()
        assert detected and detected.endswith("chrome.exe")

    # Windows Session 0 service must refuse interactive desktop launch
    with (
        patch.object(browser_manager, "is_windows", return_value=True),
        patch.dict("os.environ", {"SESSIONNAME": "Services"}, clear=False),
    ):
        assert browser_manager.interactive_display_available() is False


def test_profile_isolation_and_lock_detection(tmp_path, settings):
    settings.BROWSER_PROFILE_ROOT = tmp_path

    p_a = browser_manager.get_user_profile_dir("selenium", "userA-id", "naukri")
    p_b = browser_manager.get_user_profile_dir("selenium", "userB-id", "naukri")
    p_pw = browser_manager.get_user_profile_dir("playwright", "userA-id", "linkedin")

    assert p_a != p_b
    assert p_a != p_pw
    assert "selenium" in str(p_a) and "user_usera-id" in str(p_a)
    assert "playwright" in str(p_pw) and "user_usera-id" in str(p_pw)

    # Path traversal sanitized strictly inside BROWSER_PROFILE_ROOT
    p_trav = browser_manager.get_user_profile_dir("selenium", "../../etc", "../passwd")
    assert p_trav.resolve().is_relative_to(tmp_path.resolve())

    # Profile lock detection catches Chromium SingletonLock / lockfile
    locked, _ = browser_manager.is_profile_locked(p_a)
    assert locked is False
    (p_a / "SingletonLock").write_text("1234", encoding="utf-8")
    locked, msg = browser_manager.is_profile_locked(p_a)
    assert locked is True
    assert "SingletonLock" in msg


def test_field_verifier_normalization_and_masking():
    assert field_verifier.verify_field_value("Aarav  Sharma", "aarav sharma", "text")[0] is True
    assert field_verifier.verify_field_value("+91 98765-43210", "+919876543210", "tel")[0] is True
    assert field_verifier.verify_field_value("https://github.com/a/", "https://github.com/a", "url")[0] is True
    assert field_verifier.verify_field_value("aarav@example.com", "AARAV@EXAMPLE.COM", "email")[0] is True
    assert field_verifier.verify_field_value("resume_v2.pdf", "C:\\fakepath\\resume_v2.pdf", "file")[0] is True
    assert field_verifier.verify_field_value("Yes", "checked", "checkbox")[0] is True

    # Wrong / cleared values MUST NOT pass verification
    ok, st, _ = field_verifier.verify_field_value("Aarav Sharma", "Someone Else", "text")
    assert ok is False and st == "needs_attention"
    ok2, st2, _ = field_verifier.verify_field_value("Aarav Sharma", "", "text")
    assert ok2 is False and st2 == "failed"
    ok3, st3, _ = field_verifier.verify_field_value("resume.pdf", "", "file")
    assert ok3 is False and st3 == "failed"

    # Sensitive preview masking
    assert "secret123" not in field_verifier.mask_preview_value("API Token", "secret123")
    assert field_verifier.mask_preview_value("Full Name", "Aarav Sharma") == "Aarav Sharma"


@pytest.mark.django_db
def test_live_preview_dedup_binary_frame_sse_and_owner_isolation(user, other_user):
    company = Company.objects.create(name="LivePreview Corp", slug="livepreview-corp")
    job = Job.objects.create(
        company=company,
        source_code="greenhouse",
        external_id="live-job-1",
        title="Backend Engineer",
        apply_url="https://example.com/apply/live",
        description="Python",
    )
    app_a = Application.objects.create(user=user, job=job, status="in_progress")
    app_id = str(app_a.id)

    live_preview.init_live_state(app_id, job.apply_url, owner_id=str(user.id), engine="playwright")
    fake_jpg = b"\xff\xd8\xff\xe0" + b"JPEGDATA" * 100
    assert live_preview.update_live_state(app_id, stage="page_loaded", action_message="Loaded", screenshot_bytes=fake_jpg, force_frame=True) is True
    # Duplicate identical frame is skipped cleanly (deduped by SHA-1)
    assert live_preview.update_live_state(app_id, stage="detecting_form", action_message="Detecting", screenshot_bytes=fake_jpg, force_frame=True) is False

    # Field status events update counts immediately
    live_preview.upsert_field_status(app_id, field_key="name", label="Full Name", expected_value="Aarav", actual_value="Aarav", status="verified", required=True, log_event=True)
    live_preview.upsert_field_status(app_id, field_key="auth", label="Work Authorization", status="manual_input_required", required=True, log_event=True)

    c_a = APIClient(); c_a.force_authenticate(user=user)
    c_b = APIClient(); c_b.force_authenticate(user=other_user)

    # Delta poll omits base64 when since_seq matches
    st_delta = c_a.get(f"/api/v1/applications/{app_id}/live/?since_seq=1")
    assert st_delta.status_code == 200
    assert st_delta.data["live"]["frame_data_uri"] == ""
    assert st_delta.data["live"]["fields_total"] == 2
    assert st_delta.data["live"]["fields_completed"] == 1
    assert st_delta.data["live"]["fields_remaining"] == 1

    # Binary frame endpoint returns JPEG + ETag 304 support
    fr = c_a.get(f"/api/v1/applications/{app_id}/live/frame/")
    assert fr.status_code == 200
    assert fr["Content-Type"] == "image/jpeg"
    assert fr.content == fake_jpg
    etag = fr["ETag"]
    assert c_a.get(f"/api/v1/applications/{app_id}/live/frame/", HTTP_IF_NONE_MATCH=etag).status_code == 304

    # Owner isolation: User B MUST NOT access User A's live state, frame, or SSE stream
    assert c_b.get(f"/api/v1/applications/{app_id}/live/").status_code == 404
    assert c_b.get(f"/api/v1/applications/{app_id}/live/frame/").status_code == 404
    assert c_b.get(f"/api/v1/applications/{app_id}/live/events/").status_code == 404

    # Direct helper check also enforces owner_id
    assert live_preview.get_frame_bytes(app_id, owner_id=str(other_user.id))[0] == b""
    assert live_preview.get_live_state(app_id, owner_id=str(other_user.id))["fields"] == []

    # Complete SSE stream returns snapshot + done cleanly
    live_preview.update_live_state(app_id, status="ready_to_review", stage="awaiting_review")
    sse = c_a.get(f"/api/v1/applications/{app_id}/live/events/")
    assert sse.status_code == 200
    assert sse["Content-Type"].startswith("text/event-stream")
    chunks = b"".join(sse.streaming_content).decode("utf-8")
    assert "event: snapshot" in chunks
    assert "Full Name" in chunks
    assert "event: done" in chunks


@pytest.mark.django_db
def test_apply_defaults_to_review_mode_never_auto_submits(user, sample_txt_resume):
    from apps.applications.services import initiate_or_resume_application
    from apps.resumes.models import Resume

    company = Company.objects.create(name="SafetyCheck Corp", slug="safetycheck-corp")
    job = Job.objects.create(
        company=company,
        source_code="generic_form",
        external_id="safe-job-1",
        title="Python Intern",
        apply_url="http://127.0.0.1:9999/mock-ats/safe-job/",
        description="Python",
    )
    Resume.objects.create(
        user=user,
        title="Default Resume",
        file=sample_txt_resume,
        original_filename="aarav_resume.txt",
        file_format="txt",
        file_size_bytes=100,
        sha256="abc123",
        is_default=True,
    )
    # Even when user.preferences.auto_submit_when_confident is True, Apply MUST pass preview_only=True
    with patch("apps.applications.services._finalize_automation_run") as mock_run:
        mock_run.return_value = (Application(user=user, job=job, status="ready_to_review"), 200)
        initiate_or_resume_application(user=user, job=job, mode="apply", async_mode=False, skip_live_precheck=True)
        _, kwargs = mock_run.call_args
        assert kwargs["preview_only"] is True
        assert mock_run.call_args.args[5] is False  # auto_submit param
