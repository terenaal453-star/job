import pytest
from rest_framework.test import APIClient


@pytest.mark.django_db
def test_health_and_user_isolation(user, other_user, sample_txt_resume):
    anon = APIClient()
    h = anon.get("/api/v1/health/")
    assert h.status_code == 200
    assert h.json()["status"] == "ok"

    # Unauthenticated request denied
    assert anon.get("/api/v1/candidates/profile/").status_code in {401, 403}

    c1 = APIClient()
    c1.force_authenticate(user=user)
    up = c1.post(
        "/api/v1/resumes/upload/",
        {"file": sample_txt_resume, "trigger_discovery": "false"},
        format="multipart",
    )
    resume_id = up.data["resume"]["id"]

    # Another user MUST NOT access user 1's resume
    c2 = APIClient()
    c2.force_authenticate(user=other_user)
    assert c2.get(f"/api/v1/resumes/{resume_id}/download/").status_code == 404

    # Data export works
    exp = c1.get("/api/v1/auth/export/")
    assert exp.status_code == 200
    assert exp.data["candidate_profile"]["email"] == "aarav.deshmukh@example.com"

    # Overview metrics return live DB counts
    ov = c1.get("/api/v1/analytics/overview/")
    assert ov.status_code == 200
    assert ov.data["metrics"]["resumes_uploaded"] == 1
