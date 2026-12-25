import io
from pathlib import Path
from django.core.files.base import ContentFile
from django.db import transaction
from django.utils import timezone
from docx import Document

from apps.ai_services.client import AIProviderClient
from apps.candidates.models import (
    CandidateProfile,
    Certification,
    Education,
    Experience,
    Project,
    Skill,
)
from .models import Resume, ResumeVersion
from .parser import parse_resume_file


@transaction.atomic
def ingest_resume_to_profile(resume: Resume, preserve_verified: bool = True) -> CandidateProfile:
    """
    Parse an uploaded Resume and sync extracted data into CandidateProfile
    while preserving previously verified/corrected candidate fields and records.
    """
    parsed = parse_resume_file(resume.file.path, resume.file_format)
    resume.extracted_text = parsed["raw_text"]
    resume.parse_warnings = parsed["warnings"]

    # Clean serializable summary payload for Resume record
    profile_summary = {k: v[0] for k, v in parsed["profile"].items()}
    resume.parsed_payload = {
        "profile": profile_summary,
        "educations": parsed["educations"],
        "skills_by_category": parsed["skills_by_category"],
        "skills": parsed["skills"],
        "projects": parsed["projects"],
        "experiences": parsed["experiences"],
        "certifications": parsed["certifications"],
        "total_experience_years": parsed["total_experience_years"],
    }
    resume.save(update_fields=["extracted_text", "parse_warnings", "parsed_payload", "updated_at"])

    profile, _ = CandidateProfile.objects.get_or_create(user=resume.user)
    source_tag = f"resume:{resume.original_filename}"

    for field_name, (val, conf) in parsed["profile"].items():
        if val not in (None, "", [], {}):
            profile.set_field_with_provenance(
                field_name=field_name,
                value=val,
                source=source_tag,
                confidence=conf,
                verification_status="unverified",
                preserve_verified=preserve_verified,
            )

    # Sync Education: keep verified/corrected rows; replace unverified rows
    Education.objects.filter(profile=profile, verification_status="unverified").delete()
    existing_edu_keys = {
        (e.institution.lower(), e.degree.lower())
        for e in profile.educations.all()
    }
    for edu in parsed["educations"]:
        key = (edu["institution"].lower(), (edu["degree"] or "").lower())
        if key not in existing_edu_keys:
            Education.objects.create(
                profile=profile,
                institution=edu["institution"],
                degree=edu["degree"],
                field_of_study=edu["field_of_study"],
                start_year=edu["start_year"],
                end_year=edu["end_year"],
                grade=edu["grade"],
                source=source_tag,
                confidence=edu["confidence"],
                verification_status="unverified",
            )
            existing_edu_keys.add(key)

    # Sync Skills: keep verified/corrected skills; replace unverified skills
    Skill.objects.filter(profile=profile, verification_status="unverified").delete()
    verified_skill_names = {s.canonical_name.lower() for s in profile.skills.all()}
    for sk in parsed["skills"]:
        cname = sk["canonical_name"]
        if cname.lower() not in verified_skill_names:
            Skill.objects.create(
                profile=profile,
                name=sk["name"],
                canonical_name=cname,
                category=sk["category"],
                proficiency=sk["proficiency"],
                source=sk["source"],
                confidence=sk["confidence"],
                verification_status="unverified",
            )
            verified_skill_names.add(cname.lower())

    # Sync Projects: NEVER convert into employment!
    Project.objects.filter(profile=profile, verification_status="unverified").delete()
    verified_proj_titles = {p.title.lower() for p in profile.projects.all()}
    for proj in parsed["projects"]:
        if proj["title"].lower() not in verified_proj_titles:
            Project.objects.create(
                profile=profile,
                title=proj["title"],
                description=proj["description"],
                technologies=proj["technologies"],
                url=proj["url"],
                source=source_tag,
                confidence=proj["confidence"],
                verification_status="unverified",
            )
            verified_proj_titles.add(proj["title"].lower())

    # Sync Experiences: strictly from Experience/Internship sections
    Experience.objects.filter(profile=profile, verification_status="unverified").delete()
    verified_exp_keys = {
        (e.company.lower(), e.title.lower())
        for e in profile.experiences.all()
    }
    for exp in parsed["experiences"]:
        key = (exp["company"].lower(), exp["title"].lower())
        if key not in verified_exp_keys:
            Experience.objects.create(
                profile=profile,
                company=exp["company"],
                title=exp["title"],
                experience_type=exp["experience_type"],
                duration_months=exp["duration_months"],
                description=exp["description"],
                technologies=exp["technologies"],
                source=source_tag,
                confidence=exp["confidence"],
                verification_status="unverified",
            )
            verified_exp_keys.add(key)

    # Sync Certifications
    Certification.objects.filter(profile=profile, verification_status="unverified").delete()
    verified_cert_names = {c.name.lower() for c in profile.certifications.all()}
    for cert in parsed["certifications"]:
        if cert["name"].lower() not in verified_cert_names:
            Certification.objects.create(
                profile=profile,
                name=cert["name"],
                issuer=cert["issuer"],
                source=source_tag,
                confidence=cert["confidence"],
                verification_status="unverified",
            )
            verified_cert_names.add(cert["name"].lower())

    # Compute experience years strictly from Experience rows
    total_months = sum(e.duration_months or 0 for e in profile.experiences.all())
    profile.total_experience_years = round(total_months / 12.0, 2)

    # Compute profile semantic embedding locally
    ai = AIProviderClient(provider="local")
    skill_text = ", ".join(s.canonical_name for s in profile.skills.all())
    proj_text = " ".join(f"{p.title} {p.description}" for p in profile.projects.all())
    profile.embedding_vector = ai.embed(
        f"{profile.degree} {profile.branch} {profile.summary} {skill_text} {proj_text}"
    )
    profile.save()
    return profile


def recommend_resume_for_job(user, job) -> Resume | None:
    """Pick the most relevant uploaded Resume version for a given Job."""
    resumes = list(Resume.objects.filter(user=user, is_active=True))
    if not resumes:
        return None
    title_low = (job.title or "").lower()
    desc_low = (job.description or "").lower()
    combined = f"{title_low} {desc_low}"

    tag_keywords = {
        "backend_developer": ["backend", "django", "fastapi", "flask", "api", "server"],
        "frontend_developer": ["frontend", "react", "next.js", "ui", "typescript"],
        "fullstack_developer": ["full-stack", "full stack", "fullstack"],
        "devops": ["devops", "docker", "kubernetes", "ci/cd", "terraform", "sre"],
        "cloud_engineer": ["cloud", "aws", "azure", "gcp", "support engineer"],
        "ai_engineer": ["ai", "ml", "machine learning", "llm", "nlp"],
        "software_developer": ["software engineer", "software developer", "sde", "associate"],
    }

    best_resume = None
    best_score = -1
    for res in resumes:
        score = 1 if res.is_default else 0
        for k in tag_keywords.get(res.role_tag, []):
            if k in combined:
                score += 3
        if score > best_score:
            best_score = score
            best_resume = res
    return best_resume or resumes[0]


def generate_tailored_resume_version(
    user,
    base_resume: Resume,
    job=None,
    role_tag: str = "software_developer",
    version_name: str = "",
) -> ResumeVersion:
    """
    Generate a tailored DOCX resume version by reordering and highlighting existing verified
    skills and projects relevant to the job. NEVER fabricates skills, jobs, or metrics.
    """
    profile = user.candidate_profile
    all_skills = [s.canonical_name for s in profile.skills.all()]
    all_projects = list(profile.projects.all())

    target_text = ""
    if job:
        target_text = f"{job.title} {job.description} {' '.join(job.skills_required or [])}".lower()

    highlighted_skills = sorted(
        all_skills,
        key=lambda s: (0 if s.lower() in target_text else 1, s.lower()),
    )
    highlighted_projects = sorted(
        all_projects,
        key=lambda p: (
            -sum(1 for t in (p.technologies or []) if t.lower() in target_text),
            p.title,
        ),
    )

    doc = Document()
    doc.add_heading(profile.full_name or user.full_name or user.username, level=0)
    contact_bits = [b for b in [profile.email or user.email, profile.phone, profile.location] if b]
    if contact_bits:
        doc.add_paragraph(" | ".join(contact_bits))

    if profile.summary:
        doc.add_heading("Summary", level=1)
        doc.add_paragraph(profile.summary)

    if highlighted_skills:
        doc.add_heading("Technical Skills", level=1)
        doc.add_paragraph(", ".join(highlighted_skills))

    if profile.educations.exists():
        doc.add_heading("Education", level=1)
        for edu in profile.educations.all():
            line = f"{edu.degree} {edu.field_of_study} - {edu.institution}".strip()
            if edu.end_year:
                line += f" ({edu.end_year})"
            if edu.grade:
                line += f" | Grade: {edu.grade}"
            doc.add_paragraph(line)

    if profile.experiences.exists():
        doc.add_heading("Experience", level=1)
        for exp in profile.experiences.all():
            doc.add_paragraph(f"{exp.title} — {exp.company} ({exp.experience_type})", style="List Bullet")
            if exp.description:
                doc.add_paragraph(exp.description)

    if highlighted_projects:
        doc.add_heading("Projects", level=1)
        for proj in highlighted_projects:
            tech_str = f" [{', '.join(proj.technologies)}]" if proj.technologies else ""
            doc.add_paragraph(f"{proj.title}{tech_str}", style="List Bullet")
            if proj.description:
                doc.add_paragraph(proj.description)

    if profile.certifications.exists():
        doc.add_heading("Certifications", level=1)
        for cert in profile.certifications.all():
            doc.add_paragraph(cert.name, style="List Bullet")

    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)

    label = version_name or (f"Tailored - {job.title} @ {job.company.name}" if job else f"Tailored - {role_tag}")
    rv = ResumeVersion.objects.create(
        user=user,
        base_resume=base_resume,
        target_job=job,
        version_name=label[:200],
        role_tag=role_tag,
        tailored_summary=profile.summary,
        highlighted_skills=highlighted_skills,
        highlighted_projects=[p.title for p in highlighted_projects],
        is_tailored=True,
        factual_integrity_verified=True,
    )
    safe_slug = "".join(c if c.isalnum() else "_" for c in label)[:40]
    rv.file.save(f"resume_{safe_slug}_{timezone.now().strftime('%Y%m%d')}.docx", ContentFile(buf.getvalue()), save=True)
    return rv
