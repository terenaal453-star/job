import re
from typing import Any
from django.db import transaction
from apps.ai_services.vectors import cosine_similarity
from apps.jobs.models import Job
from apps.resumes.services import recommend_resume_for_job
from apps.skills.services import expand_related_roles, normalize_skill
from .models import JobMatch

MAHARASHTRA_CITIES = {"mumbai", "pune", "nagpur", "nashik", "thane", "navi mumbai", "aurangabad", "kolhapur", "maharashtra"}


def _location_matches(job_location: str, work_mode: str, prefs) -> tuple[float, str]:
    loc_low = (job_location or "").lower()
    if work_mode == "remote" and (not prefs or prefs.open_to_remote):
        return 95.0, "Remote compatible"

    primary = (prefs.primary_location if prefs else "Maharashtra").lower()
    preferred = [p.lower() for p in (prefs.preferred_locations if prefs else ["Maharashtra", "Bengaluru", "Hyderabad", "Chennai", "Mumbai"])]

    if primary == "maharashtra" and any(city in loc_low for city in MAHARASHTRA_CITIES):
        return 100.0, "Matches primary location (Maharashtra)"
    if primary and primary in loc_low:
        return 100.0, f"Matches primary location ({primary})"
    for pref in preferred:
        if pref in loc_low or (pref == "bengaluru" and "bangalore" in loc_low):
            return 90.0, f"Matches preferred location ({pref})"
    if "india" in loc_low:
        return 75.0, "Located in India"
    if not loc_low or "anywhere" in loc_low or "global" in loc_low:
        return 70.0, "Location flexible/unspecified"
    return 35.0, f"Outside preferred locations ({job_location})"


def _salary_matches(job: Job, prefs) -> float:
    if job.salary_min_lpa is None and job.salary_max_lpa is None:
        return 75.0  # Neutral when salary not disclosed
    target_min = prefs.salary_min_lpa if prefs else 8.0
    job_max = job.salary_max_lpa or job.salary_min_lpa or 0.0
    if job_max >= target_min:
        return 100.0
    if job_max >= target_min * 0.75:
        return 75.0
    return 45.0


def _education_matches(profile, job: Job) -> tuple[float, list[str]]:
    warnings = []
    desc_low = f"{job.title} {job.description}".lower()
    deg_low = f"{profile.degree} {profile.branch}".lower()

    if re.search(r"\bph\.?d\b|\bdoctorate\b", desc_low) and "phd" not in deg_low:
        warnings.append("Job appears to require a PhD/Doctorate.")
        return 25.0, warnings
    if re.search(r"\bonly\s+m\.?tech\b|\bm\.?tech\s+required\b", desc_low) and "m.tech" not in deg_low:
        warnings.append("Job states Master's/M.Tech requirement.")
        return 45.0, warnings

    if any(k in deg_low for k in ["b.tech", "b.e", "computer science", "cse", "it", "software", "bca", "mca", "b.sc"]):
        return 95.0, warnings
    if profile.educations.exists() or profile.degree:
        return 80.0, warnings
    return 65.0, warnings


def _experience_matches(profile, job: Job) -> tuple[float, str, str | None]:
    cand_exp = float(profile.total_experience_years or 0.0)
    min_req = float(job.min_experience_years or 0.0)

    if job.experience_level in {"fresher", "entry_level"} or min_req <= 1.0:
        return 100.0, "Fresher / entry-level compatible", None

    if cand_exp >= min_req:
        return 100.0, f"Meets {min_req:.1f}+ yrs experience requirement", None

    gap = round(min_req - cand_exp, 1)
    if min_req >= 4.0 or job.experience_level == "senior":
        return 15.0, f"Requires {min_req:.0f}+ yrs experience; candidate has {cand_exp:.1f} yrs", "ineligible"
    if min_req >= 2.0 and cand_exp < 0.5:
        return 35.0, f"Requires {min_req:.1f}+ yrs experience; candidate has {cand_exp:.1f} yrs", "conditional"
    return max(40.0, 90.0 - gap * 20.0), f"Minor experience gap ({gap} yrs)", "conditional"


def evaluate_job_match(user, job: Job) -> JobMatch:
    from apps.candidates.models import CandidateProfile

    profile, _ = CandidateProfile.objects.get_or_create(user=user)
    prefs = getattr(user, "preferences", None)
    weights = prefs.get_weights_dict() if prefs else {
        "technical": 30, "role": 25, "education": 15, "experience": 15, "location": 10, "salary": 5
    }
    total_weight = max(1, sum(weights.values()))

    # 1. Technical skills evaluation (distinguish listed/verified vs project-only)
    cand_skills_qs = list(profile.skills.all())
    confirmed_set = {
        s.canonical_name
        for s in cand_skills_qs
        if s.proficiency != "mentioned_in_project"
    }
    project_only_set = {
        s.canonical_name
        for s in cand_skills_qs
        if s.proficiency == "mentioned_in_project"
    }
    all_cand_set = confirmed_set | project_only_set

    job_skills = [normalize_skill(s)[0] for s in (job.skills_required or []) if s]
    job_skills = list(dict.fromkeys(s for s in job_skills if s))

    confirmed_matching = [s for s in job_skills if s in confirmed_set]
    partially_demonstrated = [s for s in job_skills if s in project_only_set and s not in confirmed_set]
    missing_skills = [s for s in job_skills if s not in all_cand_set]

    if job_skills:
        effective_hits = len(confirmed_matching) + 0.7 * len(partially_demonstrated)
        tech_score = min(100.0, (effective_hits / len(job_skills)) * 100.0)
    else:
        tech_score = 72.0 if all_cand_set else 50.0

    # 2. Role & semantic similarity
    related_roles = expand_related_roles(list(all_cand_set), prefs.preferred_roles if prefs else [])
    title_low = (job.title or "").lower()
    role_hit_score = 45.0
    for idx, role in enumerate(related_roles):
        role_tokens = [t for t in role.lower().split() if len(t) > 2]
        if role.lower() in title_low:
            role_hit_score = 100.0 if idx < 8 else 90.0
            break
        if role_tokens and all(t in title_low for t in role_tokens):
            role_hit_score = 92.0
            break
        if role_tokens and any(t in title_low for t in role_tokens):
            role_hit_score = max(role_hit_score, 74.0)

    sem_sim = cosine_similarity(profile.embedding_vector or [], job.embedding_vector or [])
    sem_score = max(0.0, min(100.0, (sem_sim + 0.15) * 115.0)) if sem_sim else 60.0
    role_score = round(0.65 * role_hit_score + 0.35 * sem_score, 1)

    # 3. Education
    edu_score, edu_warnings = _education_matches(profile, job)

    # 4. Experience
    exp_score, exp_gap_text, exp_eligibility_flag = _experience_matches(profile, job)

    # 5. Location
    loc_score, loc_reason = _location_matches(job.location, job.work_mode, prefs)

    # 6. Salary
    sal_score = _salary_matches(job, prefs)

    weighted_total = (
        tech_score * weights["technical"]
        + role_score * weights["role"]
        + edu_score * weights["education"]
        + exp_score * weights["experience"]
        + loc_score * weights["location"]
        + sal_score * weights["salary"]
    ) / total_weight

    # Separate Eligibility Assessment & Strict Cap on Ineligible Roles
    mandatory_unmet: list[str] = []
    warnings: list[str] = list(edu_warnings)
    eligibility_status = "eligible"

    if exp_eligibility_flag == "ineligible":
        eligibility_status = "ineligible"
        mandatory_unmet.append(exp_gap_text)
        warnings.append(f"Mandatory experience not met: {exp_gap_text}")
    elif exp_eligibility_flag == "conditional":
        eligibility_status = "conditional"
        warnings.append(exp_gap_text)

    if edu_warnings:
        eligibility_status = "ineligible"
        mandatory_unmet.extend(edu_warnings)

    if len(job_skills) >= 4 and len(confirmed_matching) == 0 and len(partially_demonstrated) == 0:
        eligibility_status = "ineligible" if eligibility_status != "ineligible" else eligibility_status
        msg = "None of the required technical skills matched candidate profile."
        mandatory_unmet.append(msg)
        warnings.append(msg)

    # Never rank an ineligible job as an excellent or strong match!
    if eligibility_status == "ineligible":
        weighted_total = min(weighted_total, 58.0)
    elif eligibility_status == "conditional":
        weighted_total = min(weighted_total, 78.0)

    overall = round(max(0.0, min(100.0, weighted_total)), 1)
    if overall >= 85.0:
        classification = "excellent"
    elif overall >= 75.0:
        classification = "strong"
    elif overall >= 65.0:
        classification = "potential"
    else:
        classification = "weak"

    explanation_parts = [
        f"Overall {overall}% ({classification.title()} Match).",
        f"Technical: {round(tech_score)}% ({len(confirmed_matching)} confirmed, {len(partially_demonstrated)} project-mentioned, {len(missing_skills)} missing).",
        f"Role alignment: {round(role_score)}%.",
        f"Experience: {exp_gap_text}.",
        f"Location: {loc_reason}.",
    ]
    if mandatory_unmet:
        explanation_parts.append("Eligibility blockers: " + "; ".join(mandatory_unmet))

    rec_resume = recommend_resume_for_job(user, job)

    match_obj, _ = JobMatch.objects.update_or_create(
        user=user,
        job=job,
        defaults={
            "overall_score": overall,
            "classification": classification,
            "eligibility_status": eligibility_status,
            "eligibility_warnings": warnings,
            "technical_score": round(tech_score, 1),
            "role_score": round(role_score, 1),
            "education_score": round(edu_score, 1),
            "experience_score": round(exp_score, 1),
            "location_score": round(loc_score, 1),
            "salary_score": round(sal_score, 1),
            "confirmed_matching_skills": confirmed_matching,
            "partially_demonstrated_skills": partially_demonstrated,
            "missing_skills": missing_skills,
            "mandatory_unmet": mandatory_unmet,
            "experience_gap_text": exp_gap_text,
            "explanation": " ".join(explanation_parts),
            "recommended_resume": rec_resume,
        },
    )
    return match_obj


@transaction.atomic
def match_jobs_for_user(user, jobs_qs=None) -> int:
    jobs = list(jobs_qs if jobs_qs is not None else Job.objects.filter(is_active=True)[:300])
    count = 0
    for job in jobs:
        evaluate_job_match(user, job)
        count += 1
    return count
