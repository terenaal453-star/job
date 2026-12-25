import pytest
from apps.candidate_memory.services import resolve_question_answer, save_candidate_memory_answer


@pytest.mark.django_db
def test_semantic_memory_storage_and_reuse(user):
    save_candidate_memory_answer(
        user=user,
        question="What is your expected salary?",
        answer="9 LPA",
        confirmed=True,
    )
    # Equivalent question phrasings resolve to remembered answer
    r1 = resolve_question_answer(user, "Desired compensation?")
    assert r1["status"] == "resolved"
    assert r1["answer"] == "9 LPA"
    assert r1["source"] == "candidate_memory"

    r2 = resolve_question_answer(user, "Salary expectation (CTC)")
    assert r2["status"] == "resolved"
    assert r2["answer"] == "9 LPA"


@pytest.mark.django_db
def test_unknown_and_sensitive_and_secret_guardrails(user):
    # Unknown stays UNKNOWN
    unknown = resolve_question_answer(user, "What is your notice period?")
    assert unknown["status"] == "missing"
    assert unknown["answer"] is None

    # Sensitive question defaults to ask_each_time
    mem = save_candidate_memory_answer(
        user=user,
        question="Do you require visa sponsorship?",
        answer="No",
        confirmed=True,
    )
    assert mem.is_sensitive is True
    assert mem.reuse_permission == "ask_each_time"
    sens_res = resolve_question_answer(user, "Will you require sponsorship for a visa?")
    assert sens_res["status"] == "needs_confirmation"
    assert sens_res["suggested_answer"] == "No"

    # Secrets/passwords/OTPs strictly refused
    with pytest.raises(ValueError):
        save_candidate_memory_answer(user, "Enter your portal password", "hunter2")
    blocked = resolve_question_answer(user, "Please enter OTP code")
    assert blocked["status"] == "blocked_secret"
