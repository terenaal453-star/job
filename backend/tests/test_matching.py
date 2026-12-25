import pytest
from apps.companies.models import Company
from apps.job_sources.connectors import save_normalized_job
from apps.matching.services import evaluate_job_match
from apps.skills.services import expand_related_roles


@pytest.mark.django_db
def test_matching_scores_and_ineligible_cap(api_client, user, sample_txt_resume):
    api_client.post(
        "/api/v1/resumes/upload/",
        {"file": sample_txt_resume, "trigger_discovery": "false"},
        format="multipart",
    )
    comp = Company.objects.create(name="MatchCo", slug="matchco")

    good_job, _ = save_normalized_job(
        {
            "source_code": "greenhouse",
            "external_id": "good-1",
            "title": "Graduate Python Backend Developer",
            "location": "Pune, Maharashtra",
            "description": "Entry-level fresher role using Python, Django, PostgreSQL, Docker, and Kubernetes. Salary 9 LPA.",
            "apply_url": "https://boards.greenhouse.io/matchco/jobs/1",
        },
        comp,
        None,
    )
    senior_job, _ = save_normalized_job(
        {
            "source_code": "greenhouse",
            "external_id": "bad-1",
            "title": "Senior Staff Architect",
            "location": "New York, USA",
            "description": "Requires 7+ years of experience in Rust and Go distributed systems. PhD required.",
            "apply_url": "https://boards.greenhouse.io/matchco/jobs/2",
        },
        comp,
        None,
    )

    m_good = evaluate_job_match(user, good_job)
    assert m_good.eligibility_status == "eligible"
    assert m_good.overall_score >= 85.0
    assert m_good.classification == "excellent"
    assert "Python" in m_good.confirmed_matching_skills
    assert "Kubernetes" in m_good.partially_demonstrated_skills

    # Ineligible job MUST NEVER be ranked Excellent or Strong!
    m_senior = evaluate_job_match(user, senior_job)
    assert m_senior.eligibility_status == "ineligible"
    assert m_senior.overall_score < 65.0
    assert m_senior.classification == "weak"
    assert len(m_senior.mandatory_unmet) >= 1


def test_related_role_expansion():
    roles = expand_related_roles(["Python", "Django"])
    assert "Backend Developer" in roles
    assert "Graduate Engineer Trainee" in roles
    assert "Associate Software Engineer" in roles
