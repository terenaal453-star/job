import pytest
from django.core.files.uploadedfile import SimpleUploadedFile


@pytest.mark.django_db
def test_upload_and_parse_txt_resume(api_client, sample_txt_resume):
    resp = api_client.post(
        "/api/v1/resumes/upload/",
        {"file": sample_txt_resume, "trigger_discovery": "false"},
        format="multipart",
    )
    assert resp.status_code == 201
    profile = resp.data["profile"]
    assert profile["full_name"] == "Aarav Deshmukh"
    assert profile["email"] == "aarav.deshmukh@example.com"
    assert "9876543210" in profile["phone"]
    assert "Pune" in profile["location"]
    assert "VIT Bhopal" in profile["college_university"]
    assert profile["graduation_year"] == 2027
    assert "8.65" in profile["cgpa_or_percentage"]
    assert "github.com/aaravdev" in profile["portfolio_links"]["github"]
    assert "linkedin.com/in/aaravdev" in profile["portfolio_links"]["linkedin"]

    # Projects MUST NEVER be converted into employment!
    assert len(profile["projects"]) >= 1
    assert len(profile["experiences"]) == 0
    assert profile["total_experience_years"] == 0.0

    # Skill mentioned ONLY in project must be marked 'mentioned_in_project'
    skills_by_name = {s["canonical_name"]: s for s in profile["skills"]}
    assert "Python" in skills_by_name
    assert skills_by_name["Python"]["proficiency"] == "listed"
    assert "Kubernetes" in skills_by_name
    assert skills_by_name["Kubernetes"]["proficiency"] == "mentioned_in_project"

    # Provenance retained
    meta = profile["field_metadata"]
    assert meta["email"]["confidence"] > 0.9
    assert meta["email"]["verification_status"] == "unverified"
    assert "resume:" in meta["email"]["source"]


@pytest.mark.django_db
def test_upload_and_parse_docx_resume(api_client, sample_docx_resume):
    resp = api_client.post(
        "/api/v1/resumes/upload/",
        {"file": sample_docx_resume, "trigger_discovery": "false"},
        format="multipart",
    )
    assert resp.status_code == 201
    assert resp.data["profile"]["email"] == "aarav.deshmukh@example.com"
    assert len(resp.data["profile"]["skills"]) >= 5


@pytest.mark.django_db
def test_upload_and_parse_pdf_resume(api_client, sample_pdf_resume):
    resp = api_client.post(
        "/api/v1/resumes/upload/",
        {"file": sample_pdf_resume, "trigger_discovery": "false"},
        format="multipart",
    )
    assert resp.status_code == 201
    assert resp.data["profile"]["email"] == "aarav.deshmukh@example.com"
    assert resp.data["profile"]["graduation_year"] == 2027


@pytest.mark.django_db
def test_replacement_resume_preserves_verified_fields(api_client, sample_txt_resume):
    api_client.post(
        "/api/v1/resumes/upload/",
        {"file": sample_txt_resume, "trigger_discovery": "false"},
        format="multipart",
    )
    # Candidate corrects and verifies CGPA and Location
    patch_resp = api_client.patch(
        "/api/v1/candidates/profile/",
        {"cgpa_or_percentage": "9.02/10", "location": "Mumbai, Maharashtra"},
        format="json",
    )
    assert patch_resp.status_code == 200
    assert patch_resp.data["field_metadata"]["cgpa_or_percentage"]["verification_status"] == "corrected"

    # Upload replacement resume with older CGPA/Location
    new_resume = SimpleUploadedFile(
        "replacement.txt",
        b"Aarav Deshmukh\naarav.new@example.com\nPune, Maharashtra\nEDUCATION\nB.Tech VIT Bhopal 2023 - 2027\nCGPA: 7.50/10\n",
        content_type="text/plain",
    )
    rep = api_client.post(
        "/api/v1/resumes/upload/",
        {"file": new_resume, "trigger_discovery": "false", "preserve_verified": "true"},
        format="multipart",
    )
    assert rep.status_code == 201
    # Verified/corrected fields MUST be preserved; unverified email updated
    assert rep.data["profile"]["cgpa_or_percentage"] == "9.02/10"
    assert rep.data["profile"]["location"] == "Mumbai, Maharashtra"
    assert rep.data["profile"]["email"] == "aarav.new@example.com"


@pytest.mark.django_db
def test_upload_validation_rejects_bad_file(api_client):
    bad_ext = SimpleUploadedFile("virus.exe", b"MZ...", content_type="application/octet-stream")
    r1 = api_client.post("/api/v1/resumes/upload/", {"file": bad_ext}, format="multipart")
    assert r1.status_code == 400

    fake_pdf = SimpleUploadedFile("fake.pdf", b"not a real pdf", content_type="application/pdf")
    r2 = api_client.post("/api/v1/resumes/upload/", {"file": fake_pdf}, format="multipart")
    assert r2.status_code == 400
