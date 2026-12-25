import re
from typing import Any
from django.utils import timezone

from apps.ai_services.client import AIProviderClient
from apps.ai_services.vectors import cosine_similarity
from core.security import is_credential_or_secret_question
from .models import AnswerVerification, CandidateMemory

SENSITIVE_PATTERNS = [
    re.compile(r"\b(visa|sponsor|sponsorship|work authorization|authorized to work|citizenship|work permit)\b", re.I),
    re.compile(r"\b(gender|race|ethnicity|veteran|disability|lgbtq|religion|caste|marital)\b", re.I),
    re.compile(r"\b(criminal|conviction|felony|background check|drug test|non-compete|legal declaration|agree to terms|acknowledge)\b", re.I),
    re.compile(r"\b(current salary|current ctc|last drawn|salary history|reference name|referee)\b", re.I),
]

CANONICAL_QUESTION_MAP: list[tuple[re.Pattern, str, str]] = [
    (re.compile(r"(expected|desired|target).*(salary|compensation|ctc|pay|package)|(salary|compensation)\s*expectation", re.I), "expected_salary", "salary_expectations"),
    (re.compile(r"(current|present|last drawn).*(salary|compensation|ctc)", re.I), "current_salary", "salary_expectations"),
    (re.compile(r"(notice\s*period|how\s+soon.*join|earliest\s+start|availability\s+to\s+start|when\s+can\s+you\s+start)", re.I), "notice_period", "availability"),
    (re.compile(r"(willing\s+to\s+relocate|relocation|preferred\s+location|work\s+location)", re.I), "relocation_preference", "preferred_locations"),
    (re.compile(r"(authorized\s+to\s+work|work\s+authorization|eligible\s+to\s+work|legally\s+authorized)", re.I), "work_authorization", "work_authorization"),
    (re.compile(r"(require\s+.*sponsor|visa\s+sponsor|sponsorship)", re.I), "visa_sponsorship", "work_authorization"),
    (re.compile(r"(why\s+do\s+you\s+want\s+to\s+join|why\s+this\s+company|cover\s+letter)", re.I), "why_company", "other"),
]


def normalize_question(question: str) -> str:
    q = (question or "").strip().lower()
    q = re.sub(r"\*|\(required\)|\(optional\)", "", q, flags=re.I)
    q = re.sub(r"^(what\s+is\s+your|please\s+enter\s+your|please\s+provide\s+your|enter\s+your|provide\s+your|specify\s+your)\s+", "", q)
    q = re.sub(r"[^a-z0-9\s]+", " ", q)
    q = re.sub(r"\s+", " ", q).strip()
    return q[:500]


def canonical_concept_key(question: str) -> str | None:
    for pattern, key, _ in CANONICAL_QUESTION_MAP:
        if pattern.search(question or ""):
            return key
    return None


def classify_question(question: str) -> tuple[str, bool]:
    is_sensitive = any(p.search(question or "") for p in SENSITIVE_PATTERNS)
    for pattern, _, category in CANONICAL_QUESTION_MAP:
        if pattern.search(question or ""):
            return category, is_sensitive
    low = (question or "").lower()
    if any(k in low for k in ["cgpa", "gpa", "degree", "university", "college", "graduation"]):
        return "education", False
    if any(k in low for k in ["linkedin", "github", "portfolio", "phone", "email"]):
        return "contact_details", False
    if any(k in low for k in ["declare", "certify", "consent", "acknowledge", "terms"]):
        return "employment_declarations", True
    if any(k in low for k in ["experience", "years"]):
        return "employment", False
    return "other", is_sensitive


def save_candidate_memory_answer(
    user,
    question: str,
    answer: str,
    category: str | None = None,
    source: str = "candidate_prompt",
    reuse_permission: str | None = None,
    confirmed: bool = True,
    application=None,
) -> CandidateMemory:
    if is_credential_or_secret_question(question):
        raise ValueError("Passwords, OTPs, and authentication credentials cannot be stored in Candidate Memory.")

    norm = normalize_question(question)
    detected_cat, is_sensitive = classify_question(question)
    final_category = category or detected_cat

    if reuse_permission is None:
        # Sensitive / legal / work authorization defaults to ask_each_time unless explicitly granted 'always'
        reuse_permission = "ask_each_time" if is_sensitive else "always"

    ai = AIProviderClient(provider="local")
    emb = ai.embed(f"{question} {norm}")

    existing = CandidateMemory.objects.filter(user=user, normalized_question=norm).first()
    if existing:
        prev_ans = existing.answer
        existing.original_question = question
        existing.answer = answer
        existing.category = final_category
        existing.source = source
        existing.verification_status = "verified" if confirmed else "pending"
        existing.confidence = 1.0 if confirmed else 0.7
        existing.reuse_permission = reuse_permission
        existing.is_sensitive = is_sensitive
        existing.embedding_vector = emb
        if confirmed:
            existing.last_confirmed_at = timezone.now()
        existing.save()
        mem = existing
    else:
        prev_ans = ""
        mem = CandidateMemory.objects.create(
            user=user,
            original_question=question,
            normalized_question=norm,
            answer=answer,
            category=final_category,
            source=source,
            verification_status="verified" if confirmed else "pending",
            confidence=1.0 if confirmed else 0.7,
            last_confirmed_at=timezone.now() if confirmed else None,
            reuse_permission=reuse_permission,
            is_sensitive=is_sensitive,
            embedding_vector=emb,
        )

    if confirmed:
        AnswerVerification.objects.create(
            memory=mem,
            application=application,
            verified_by_user=True,
            previous_answer=prev_ans,
            confirmed_answer=answer,
            notes=f"Confirmed via {source}",
        )
    return mem


def find_best_memory_match(user, question: str) -> tuple[CandidateMemory | None, float]:
    norm = normalize_question(question)
    entries = list(
        CandidateMemory.objects.filter(
            user=user,
            verification_status__in=["verified", "corrected"],
        ).exclude(reuse_permission="never")
    )
    if not entries:
        return None, 0.0

    # 1. Exact normalized match
    for mem in entries:
        if mem.normalized_question == norm:
            return mem, 1.0

    # 2. Canonical concept match (e.g., "Desired compensation" <-> "Expected salary")
    q_concept = canonical_concept_key(question)
    if q_concept:
        for mem in entries:
            if canonical_concept_key(mem.original_question) == q_concept:
                return mem, 0.94

    # 3. Semantic vector similarity
    ai = AIProviderClient(provider="local")
    q_vec = ai.embed(f"{question} {norm}")
    best_mem = None
    best_sim = 0.0
    for mem in entries:
        sim = cosine_similarity(q_vec, mem.embedding_vector or [])
        if sim > best_sim:
            best_sim = sim
            best_mem = mem

    if best_mem and best_sim >= 0.72:
        return best_mem, round(best_sim, 3)
    return None, 0.0


def _match_profile_fact(profile, question: str) -> tuple[str | None, str | None]:
    """
    Map standard factual fields strictly from extracted/verified CandidateProfile.
    Never invents unknown values or reads UserPreference defaults as facts.
    """
    if not profile:
        return None, None
    low = (question or "").lower()

    # Exact / clear profile contact & education fields
    if re.search(r"\b(full\s*name|your\s*name|candidate\s*name)\b|^name\b", low):
        return (profile.full_name or None), "profile.full_name"
    if re.search(r"\bfirst\s*name\b", low) and profile.full_name:
        return profile.full_name.split()[0], "profile.full_name"
    if re.search(r"\blast\s*name\b", low) and profile.full_name:
        parts = profile.full_name.split()
        return (parts[-1] if len(parts) > 1 else ""), "profile.full_name"
    if re.search(r"\b(e-?mail|email\s*address)\b", low):
        return (profile.email or None), "profile.email"
    if re.search(r"\b(phone|mobile|contact\s*number|telephone)\b", low):
        return (profile.phone or None), "profile.phone"
    if re.search(r"\b(current\s*location|city|address|location)\b", low) and "relocate" not in low and "preferred" not in low:
        return (profile.location or None), "profile.location"

    links = profile.portfolio_links or {}
    if "linkedin" in low:
        return (links.get("linkedin") or None), "profile.portfolio_links.linkedin"
    if "github" in low:
        return (links.get("github") or None), "profile.portfolio_links.github"
    if any(k in low for k in ["portfolio", "website", "personal site", "blog"]):
        return (links.get("portfolio") or links.get("github") or None), "profile.portfolio_links.portfolio"

    if any(k in low for k in ["university", "college", "school", "institution"]):
        return (profile.college_university or None), "profile.college_university"
    if re.search(r"\bdegree\b", low):
        return (profile.degree or None), "profile.degree"
    if any(k in low for k in ["branch", "major", "specialization", "field of study"]):
        return (profile.branch or None), "profile.branch"
    if any(k in low for k in ["graduation year", "year of graduation", "passing year"]):
        return (str(profile.graduation_year) if profile.graduation_year else None), "profile.graduation_year"
    if any(k in low for k in ["cgpa", "gpa", "percentage", "marks"]):
        return (profile.cgpa_or_percentage or None), "profile.cgpa_or_percentage"

    return None, None


def _match_select_option(answer: str, options: list[str]) -> str | None:
    if not options:
        return answer
    ans_low = answer.strip().lower()
    for opt in options:
        if opt.strip().lower() == ans_low:
            return opt
    for opt in options:
        if ans_low in opt.strip().lower() or opt.strip().lower() in ans_low:
            return opt
    return None


def resolve_question_answer(
    user,
    question: str,
    options: list[str] | None = None,
) -> dict[str, Any]:
    """
    Resolve an application form question using verified CandidateProfile facts or
    verified CandidateMemory. Never invents unknown/sensitive answers.
    """
    if is_credential_or_secret_question(question):
        return {
            "status": "blocked_secret",
            "answer": None,
            "reason": "Credentials/OTPs must be entered manually by the candidate.",
        }

    category, is_sensitive = classify_question(question)
    from apps.candidates.models import CandidateProfile

    profile = CandidateProfile.objects.filter(user=user).first()

    # 1. Verified CandidateProfile facts (never sensitive declarations)
    if not is_sensitive:
        fact_val, fact_src = _match_profile_fact(profile, question)
        if fact_val:
            matched_val = _match_select_option(fact_val, options or []) if options else fact_val
            if matched_val:
                return {
                    "status": "resolved",
                    "answer": matched_val,
                    "source": fact_src,
                    "confidence": 0.96,
                    "category": category,
                    "is_sensitive": False,
                }

    # 2. Verified CandidateMemory
    mem, sim = find_best_memory_match(user, question)
    if mem:
        matched_val = _match_select_option(mem.answer, options or []) if options else mem.answer
        if mem.reuse_permission == "always" and not (mem.is_sensitive and mem.reuse_permission != "always"):
            if matched_val:
                return {
                    "status": "resolved",
                    "answer": matched_val,
                    "source": "candidate_memory",
                    "memory_id": str(mem.id),
                    "confidence": sim,
                    "category": mem.category,
                    "is_sensitive": mem.is_sensitive,
                }
        elif mem.reuse_permission == "ask_each_time":
            return {
                "status": "needs_confirmation",
                "suggested_answer": mem.answer,
                "memory_id": str(mem.id),
                "confidence": sim,
                "category": mem.category,
                "is_sensitive": mem.is_sensitive,
            }

    # 3. Remain UNKNOWN
    return {
        "status": "missing",
        "answer": None,
        "category": category,
        "is_sensitive": is_sensitive,
    }


def record_memory_usage(memory_id: str, application) -> None:
    mem = CandidateMemory.objects.filter(id=memory_id).first()
    if not mem or not application:
        return
    history = list(mem.application_history or [])
    history.append(
        {
            "application_id": str(application.id),
            "company": application.job.company.name,
            "position": application.job.title,
            "used_at": timezone.now().isoformat(),
        }
    )
    mem.application_history = history[-50:]
    mem.save(update_fields=["application_history", "updated_at"])
