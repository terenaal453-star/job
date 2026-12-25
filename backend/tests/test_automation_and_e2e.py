"""
Full end-to-end Playwright workflow test covering:
1. Upload resume & extract profile
2. Discover/create jobs pointing to local built-in Mock ATS (never real employers!)
3. Click Apply -> Step 1 auto-filled from resume + resume file uploaded -> advances to Step 2
4. Pauses cleanly for missing screening questions (expected salary, work mode, relocate, checkbox)
5. User supplies answers -> saved to Candidate Memory -> resumes & submits
6. Verifies actual submission confirmation ID on DOM
7. Verifies Application DB updated & 5-sheet Excel workbook updated
8. Verifies duplicate submission prevention returns HTTP 409
9. Clicks Apply on a SECOND job -> verifies Candidate Memory answer REUSE submits immediately without pausing!
10. Verifies CAPTCHA detection pauses safely with manual handoff
11. Verifies ambiguous submission marks 'submission_uncertain' instead of falsely 'submitted'
"""
from pathlib import Path
import openpyxl
import pytest

from apps.applications.excel import get_user_workbook_path
from apps.applications.mock_ats import MOCK_SUBMISSIONS
from apps.companies.models import Company
from apps.job_sources.connectors import save_normalized_job


@pytest.mark.django_db(transaction=True)
def test_full_e2e_one_click_apply_memory_reuse_and_excel(live_server, api_client, user, sample_txt_resume):
    MOCK_SUBMISSIONS.clear()

    # 1. Upload resume & extract candidate profile
    up = api_client.post(
        "/api/v1/resumes/upload/",
        {"file": sample_txt_resume, "trigger_discovery": "false"},
        format="multipart",
    )
    assert up.status_code == 201
    assert up.data["profile"]["email"] == "aarav.deshmukh@example.com"

    # 2. Seed two mock ATS jobs pointing to live_server (strictly local test env)
    comp = Company.objects.create(name="MockTech", slug="mocktech", ats_platform="custom_jsonld")
    job1, _ = save_normalized_job(
        {
            "source_code": "company_careers",
            "external_id": "mock-swe-1",
            "title": "Junior Python Developer",
            "location": "Pune, Maharashtra",
            "description": "Python, Django, SQL fresher role.",
            "apply_url": f"{live_server.url}/mock-ats/mock-swe-1/",
            "ats_platform": "generic_playwright",
        },
        comp,
        None,
    )
    job2, _ = save_normalized_job(
        {
            "source_code": "company_careers",
            "external_id": "mock-swe-2",
            "title": "Associate Backend Engineer",
            "location": "Bengaluru, India",
            "description": "Python, Django, REST APIs entry level.",
            "apply_url": f"{live_server.url}/mock-ats/mock-swe-2/",
            "ats_platform": "generic_playwright",
        },
        comp,
        None,
    )

    # 3. Click Apply on Job 1 -> Step 1 auto-filled, pauses at Step 2 for missing answers
    apply1 = api_client.post(
        "/api/v1/applications/apply/",
        {"job_id": str(job1.id), "skip_live_precheck": True},
        format="json",
    )
    assert apply1.status_code == 200
    assert apply1.data["status"] == "waiting_for_info"
    app1_id = apply1.data["id"]

    # Verify live visual browser preview captured real JPEG screenshot
    live_resp = api_client.get(f"/api/v1/applications/{app1_id}/live/")
    assert live_resp.status_code == 200
    assert live_resp.data["live"]["frame_data_uri"].startswith("data:image/jpeg;base64,")
    assert live_resp.data["live"]["frame_seq"] >= 1

    missing_keys = {q["field_key"] for q in apply1.data["missing_questions"]}
    assert "expected_salary" in missing_keys
    assert "work_mode_pref" in missing_keys
    assert "relocate" in missing_keys

    # 4. Supply missing answers -> saved to Candidate Memory -> resumes & submits
    answers_payload = []
    for q in apply1.data["missing_questions"]:
        val_map = {
            "expected_salary": "9 LPA",
            "work_mode_pref": "Hybrid",
            "relocate": "Yes",
            "confirm_accuracy": "Yes",
        }
        answers_payload.append({
            "field_key": q["field_key"],
            "question": q["question"],
            "answer": val_map[q["field_key"]],
            "save_to_memory": True,
            "reuse_permission": "always",
        })

    resume_resp = api_client.post(
        f"/api/v1/applications/{app1_id}/submit-answers/",
        {"answers": answers_payload},
        format="json",
    )
    assert resume_resp.status_code == 200
    assert resume_resp.data["status"] == "submitted", f"Got logs: {resume_resp.data['logs']}"
    assert resume_resp.data["confirmation_reference"].startswith("JP-")
    assert len(MOCK_SUBMISSIONS) == 1
    assert MOCK_SUBMISSIONS[0]["expected_salary"] == "9 LPA"
    assert MOCK_SUBMISSIONS[0]["resume_name"].endswith(".txt")

    # 5. Verify 5-sheet Excel tracker updated automatically
    wb_path = get_user_workbook_path(user)
    assert Path(wb_path).exists()
    wb = openpyxl.load_workbook(str(wb_path))
    assert set(wb.sheetnames) == {
        "Applications",
        "Dashboard",
        "Activity Log",
        "Failed Applications",
        "Interview Tracker",
    }
    assert wb["Applications"].max_row == 2  # header + 1 application
    assert wb["Applications"].cell(row=2, column=13).value == "submitted"

    # 6. Duplicate submission prevention returns 409
    dup = api_client.post(
        "/api/v1/applications/apply/",
        {"job_id": str(job1.id), "skip_live_precheck": True},
        format="json",
    )
    assert dup.status_code == 409

    # 7. SECOND application automatically reuses Candidate Memory with zero questions!
    apply2 = api_client.post(
        "/api/v1/applications/apply/",
        {"job_id": str(job2.id), "skip_live_precheck": True},
        format="json",
    )
    assert apply2.status_code == 200
    assert apply2.data["status"] == "submitted", f"Expected auto-reuse submit, got: {apply2.data}"
    assert len(MOCK_SUBMISSIONS) == 2
    assert MOCK_SUBMISSIONS[1]["expected_salary"] == "9 LPA"


@pytest.mark.django_db(transaction=True)
def test_captcha_detection_and_uncertain_submission(live_server, api_client, sample_txt_resume):
    api_client.post(
        "/api/v1/resumes/upload/",
        {"file": sample_txt_resume, "trigger_discovery": "false"},
        format="multipart",
    )
    comp = Company.objects.create(name="GateCo", slug="gateco")

    captcha_job, _ = save_normalized_job(
        {
            "source_code": "company_careers",
            "external_id": "cap-1",
            "title": "SWE Protected",
            "location": "Remote",
            "description": "Protected form",
            "apply_url": f"{live_server.url}/mock-ats/captcha/",
            "ats_platform": "generic_playwright",
        },
        comp,
        None,
    )
    cap_resp = api_client.post(
        "/api/v1/applications/apply/",
        {"job_id": str(captcha_job.id), "skip_live_precheck": True},
        format="json",
    )
    assert cap_resp.status_code == 200
    assert cap_resp.data["status"] == "ready_to_apply"
    assert cap_resp.data["pause_reason"] == "captcha_or_login_required"
    assert cap_resp.data["handoff_payload"]["prepared_answers"]

    uncertain_job, _ = save_normalized_job(
        {
            "source_code": "company_careers",
            "external_id": "unc-1",
            "title": "SWE Ambiguous",
            "location": "Remote",
            "description": "Ambiguous confirmation",
            "apply_url": f"{live_server.url}/mock-ats/uncertain/",
            "ats_platform": "generic_playwright",
        },
        comp,
        None,
    )
    unc_resp = api_client.post(
        "/api/v1/applications/apply/",
        {"job_id": str(uncertain_job.id), "skip_live_precheck": True},
        format="json",
    )
    assert unc_resp.status_code == 200
    assert unc_resp.data["status"] == "submission_uncertain"
