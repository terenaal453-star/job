import json
import logging
import re
from datetime import datetime, timezone as dt_timezone
from typing import Any
from bs4 import BeautifulSoup
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.utils.text import slugify
import feedparser
import httpx

from apps.ai_services.client import AIProviderClient
from apps.companies.models import Company
from apps.companies.services import detect_ats_from_url, ensure_seed_companies
from apps.jobs.models import Job, build_job_dedupe_key
from apps.skills.services import expand_related_roles, extract_skills_from_text
from core.security import sanitize_untrusted_text
from .models import JobSource
from .registry import ensure_job_sources

logger = logging.getLogger(__name__)
HTTP_HEADERS = {"User-Agent": "JobPilot-Agent/1.0 (+https://github.com/jobpilot)"}


def _infer_work_mode(location: str, title: str, desc: str) -> str:
    combined = f"{location} {title} {desc[:400]}".lower()
    if "hybrid" in combined:
        return "hybrid"
    if "remote" in combined or "work from home" in combined or "wfh" in combined:
        return "remote"
    if location and location.lower() not in {"anywhere", "global", ""}:
        return "onsite"
    return "unspecified"


def _infer_employment_type(title: str, desc: str, raw_type: str = "") -> str:
    combined = f"{raw_type} {title}".lower()
    if re.search(r"\b(intern|internship|summer intern)\b", combined):
        return "internship"
    if re.search(r"\b(graduate\s+trainee|get\b|graduate\s+engineer|campus)\b", combined):
        return "graduate_trainee"
    if "contract" in combined or "freelance" in combined:
        return "contract"
    if "part-time" in combined or "part time" in combined:
        return "part_time"
    return "full_time"


def _infer_experience(title: str, desc: str) -> tuple[str, float, float | None]:
    low_title = (title or "").lower()
    low_desc = (desc or "").lower()
    if re.search(r"\b(intern|internship|fresher|new grad|graduate|trainee|entry[\s-]level)\b", low_title):
        return "fresher", 0.0, 1.0
    if re.search(r"\b(junior|associate|jr\.?|sde[\s-]?1|sde[\s-]?i|i\b)\b", low_title):
        return "entry_level", 0.0, 2.0
    if re.search(r"\b(principal|staff|architect|director|vp|head of|lead)\b", low_title):
        return "senior", 5.0, None
    if re.search(r"\b(senior|sr\.?|sde[\s-]?3|iii)\b", low_title):
        return "senior", 4.0, None

    # Parse explicit years in description: e.g., "0-2 years", "3+ years", "minimum 5 years"
    m_range = re.search(r"(\d+)\s*[-–to]+\s*(\d+)\s*\+?\s*years?\s+(?:of\s+)?(?:experience|exp)", low_desc)
    if m_range:
        mn, mx = float(m_range.group(1)), float(m_range.group(2))
        if mn <= 1:
            return "entry_level", mn, mx
        if mn <= 3:
            return "junior", mn, mx
        return "mid", mn, mx

    m_min = re.search(r"(?:minimum|at least|requires?)\s+(\d+)\+?\s*years?\s+(?:of\s+)?experience|(\d+)\+\s*years?\s+(?:of\s+)?experience", low_desc)
    if m_min:
        mn = float(m_min.group(1) or m_min.group(2))
        if mn <= 1:
            return "entry_level", mn, None
        if mn <= 3:
            return "junior", mn, None
        if mn <= 5:
            return "mid", mn, None
        return "senior", mn, None

    return "unspecified", 0.0, None


def _parse_location_parts(loc: str) -> tuple[str, str]:
    if not loc:
        return "", ""
    parts = [p.strip() for p in loc.split(",") if p.strip()]
    city = parts[0][:120] if parts else ""
    country = ""
    low = loc.lower()
    if "india" in low or any(c in low for c in ["bengaluru", "bangalore", "mumbai", "pune", "hyderabad", "chennai", "delhi", "noida", "gurgaon", "maharashtra"]):
        country = "India"
    elif "remote" in low:
        country = "Remote"
    elif len(parts) > 1:
        country = parts[-1][:100]
    return city, country


def _extract_salary_lpa(salary_text: str, desc: str) -> tuple[str, float | None, float | None, str]:
    text = salary_text or ""
    if not text:
        m = re.search(
            r"(?:(?:₹|INR|Rs\.?)\s*)?\d+(?:\.\d+)?(?:\s*[-–—to]+\s*(?:(?:₹|INR|Rs\.?)\s*)?\d+(?:\.\d+)?)?\s*(?:LPA|lakhs?)",
            desc,
            re.I,
        )
        if not m:
            m = re.search(r"(?:₹|INR|Rs\.?)\s*\d[\d,.]*(?:\s*[-–—to]+\s*(?:₹|INR|Rs\.?)?\s*\d[\d,.]*)?", desc, re.I)
        if m:
            text = m.group(0).strip()
    if not text:
        return "", None, None, ""
    if re.search(r"(?:LPA|lakhs?)", text, re.I):
        nums = re.findall(r"\d+(?:\.\d+)?", text)
        vals = [float(x) for x in nums]
        if vals:
            return text[:160], min(vals), max(vals), "INR"
    return text[:160], None, None, ""


def _parse_published_dt(val: Any) -> datetime | None:
    if not val:
        return None
    if isinstance(val, (int, float)):
        # Handle milliseconds vs seconds
        ts = val / 1000.0 if val > 1e12 else float(val)
        return datetime.fromtimestamp(ts, tz=dt_timezone.utc)
    if isinstance(val, str):
        dt = parse_datetime(val)
        if dt:
            return dt if timezone.is_aware(dt) else timezone.make_aware(dt, dt_timezone.utc)
    return None


def _get_or_create_company(name: str, website: str = "", careers_url: str = "", ats_platform: str = "unknown") -> Company:
    clean_name = (name or "Unknown Employer").strip()[:200]
    slug = slugify(clean_name) or "employer"
    existing = Company.objects.filter(slug=slug).first()
    if existing:
        return existing
    return Company.objects.create(
        name=clean_name,
        slug=slug,
        website=website[:500],
        careers_url=careers_url[:500],
        ats_platform=ats_platform,
        application_method="ats_api_and_form" if ats_platform in {"greenhouse", "lever", "ashby", "smartrecruiters", "workable"} else "career_page_form",
    )


def save_normalized_job(payload: dict[str, Any], company: Company, source: JobSource | None) -> tuple[Job, bool]:
    """Sanitize untrusted job data, compute dedupe key & skills, and upsert Job."""
    raw_desc = payload.get("description", "")
    clean_desc, injection_flags = sanitize_untrusted_text(raw_desc)
    title = (payload.get("title") or "Software Role").strip()[:250]
    apply_url = (payload.get("apply_url") or "").strip()[:800]
    source_code = payload.get("source_code") or (source.code if source else "manual")
    external_id = str(payload.get("external_id") or "")[:255]
    location = (payload.get("location") or "")[:250]

    dedupe_key = build_job_dedupe_key(company.name, title, source_code, external_id, apply_url)
    city, country = _parse_location_parts(location)
    work_mode = payload.get("work_mode") or _infer_work_mode(location, title, clean_desc)
    emp_type = payload.get("employment_type") or _infer_employment_type(title, clean_desc, payload.get("raw_type", ""))
    exp_level, min_exp, max_exp = _infer_experience(title, clean_desc)
    skills = [c for c, _ in extract_skills_from_text(f"{title}\n{clean_desc}")]
    sal_text, sal_min, sal_max, sal_curr = _extract_salary_lpa(payload.get("salary_text", ""), clean_desc)

    detected_ats, _ = detect_ats_from_url(apply_url)
    ats_platform = payload.get("ats_platform") or (detected_ats if detected_ats != "unknown" else company.ats_platform)

    ai = AIProviderClient(provider="local")
    emb = ai.embed(f"{title} {location} {' '.join(skills)} {clean_desc[:1200]}")

    defaults = {
        "company": company,
        "source": source,
        "source_code": source_code,
        "external_id": external_id,
        "title": title,
        "normalized_title": title.lower(),
        "location": location,
        "country": country,
        "city": city,
        "work_mode": work_mode,
        "employment_type": emp_type,
        "experience_level": exp_level,
        "min_experience_years": min_exp,
        "max_experience_years": max_exp,
        "salary_text": sal_text,
        "salary_min_lpa": sal_min,
        "salary_max_lpa": sal_max,
        "salary_currency": sal_curr,
        "description": clean_desc,
        "skills_required": skills,
        "apply_url": apply_url,
        "ats_platform": ats_platform,
        "published_at": _parse_published_dt(payload.get("published_at")) or timezone.now(),
        "is_active": True,
        "last_verified_active_at": timezone.now(),
        "prompt_injection_flagged": bool(injection_flags),
        "raw_metadata": payload.get("raw_metadata", {}),
        "embedding_vector": emb,
    }
    job, created = Job.objects.get_or_create(dedupe_key=dedupe_key, defaults=defaults)
    if not created:
        # Preserve previously extracted salary and skills if the refreshed payload omits them
        if not defaults["salary_text"] and job.salary_text:
            defaults["salary_text"] = job.salary_text
            defaults["salary_min_lpa"] = job.salary_min_lpa
            defaults["salary_max_lpa"] = job.salary_max_lpa
            defaults["salary_currency"] = job.salary_currency
        if not defaults["skills_required"] and job.skills_required:
            defaults["skills_required"] = job.skills_required
        for k, v in defaults.items():
            setattr(job, k, v)
        job.save()
    return job, created


# ==============================================================================
# Public ATS Connectors (Greenhouse, Lever, Ashby, SmartRecruiters, Workable, JSON-LD)
# ==============================================================================

def fetch_greenhouse_jobs(company: Company, client: httpx.Client) -> list[dict]:
    token = company.ats_board_token
    if not token:
        return []
    url = f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true"
    resp = client.get(url, timeout=12.0)
    resp.raise_for_status()
    data = resp.json()
    results = []
    for item in data.get("jobs", []):
        loc = (item.get("location") or {}).get("name", "")
        results.append({
            "source_code": "greenhouse",
            "external_id": str(item.get("id")),
            "title": item.get("title", ""),
            "location": loc,
            "description": item.get("content", ""),
            "apply_url": item.get("absolute_url", ""),
            "ats_platform": "greenhouse",
            "published_at": item.get("updated_at"),
            "raw_metadata": {"departments": [d.get("name") for d in item.get("departments", [])]},
        })
    return results


def fetch_lever_jobs(company: Company, client: httpx.Client) -> list[dict]:
    token = company.ats_board_token
    if not token:
        return []
    url = f"https://api.lever.co/v0/postings/{token}?mode=json"
    resp = client.get(url, timeout=12.0)
    resp.raise_for_status()
    items = resp.json()
    results = []
    for item in items if isinstance(items, list) else []:
        cats = item.get("categories") or {}
        desc_parts = [item.get("descriptionPlain") or item.get("description") or ""]
        for lst in item.get("lists", []):
            desc_parts.append(f"{lst.get('text', '')}: {lst.get('content', '')}")
        results.append({
            "source_code": "lever",
            "external_id": str(item.get("id")),
            "title": item.get("text", ""),
            "location": cats.get("location", ""),
            "raw_type": cats.get("commitment", ""),
            "work_mode": "remote" if item.get("workplaceType") == "remote" else ("hybrid" if item.get("workplaceType") == "hybrid" else ""),
            "description": "\n".join(desc_parts),
            "apply_url": item.get("applyUrl") or item.get("hostedUrl", ""),
            "ats_platform": "lever",
            "published_at": item.get("createdAt"),
            "raw_metadata": {"team": cats.get("team", ""), "department": cats.get("department", "")},
        })
    return results


def fetch_ashby_jobs(company: Company, client: httpx.Client) -> list[dict]:
    token = company.ats_board_token
    if not token:
        return []
    url = f"https://api.ashbyhq.com/posting-api/job-board/{token}"
    resp = client.get(url, timeout=12.0)
    resp.raise_for_status()
    data = resp.json()
    results = []
    for item in data.get("jobs", []):
        results.append({
            "source_code": "ashby",
            "external_id": str(item.get("id") or item.get("jobUrl")),
            "title": item.get("title", ""),
            "location": item.get("location", ""),
            "work_mode": "remote" if item.get("isRemote") else "",
            "raw_type": item.get("employmentType", ""),
            "description": item.get("descriptionPlain") or item.get("descriptionHtml", ""),
            "apply_url": item.get("applyUrl") or item.get("jobUrl", ""),
            "ats_platform": "ashby",
            "published_at": item.get("publishedAt"),
            "raw_metadata": {"department": item.get("department", ""), "team": item.get("team", "")},
        })
    return results


def fetch_smartrecruiters_jobs(company: Company, client: httpx.Client) -> list[dict]:
    token = company.ats_board_token
    if not token:
        return []
    url = f"https://api.smartrecruiters.com/v1/companies/{token}/postings?limit=50"
    resp = client.get(url, timeout=12.0)
    resp.raise_for_status()
    data = resp.json()
    results = []
    for item in data.get("content", []):
        loc_obj = item.get("location") or {}
        loc_str = ", ".join(filter(None, [loc_obj.get("city"), loc_obj.get("region"), loc_obj.get("country")]))
        posting_id = str(item.get("id"))
        results.append({
            "source_code": "smartrecruiters",
            "external_id": posting_id,
            "title": item.get("name", ""),
            "location": loc_str,
            "work_mode": "remote" if loc_obj.get("remote") else "",
            "raw_type": (item.get("typeOfEmployment") or {}).get("label", ""),
            "description": f"{item.get('name', '')} {(item.get('department') or {}).get('label', '')} {(item.get('experienceLevel') or {}).get('label', '')}",
            "apply_url": f"https://jobs.smartrecruiters.com/{token}/{posting_id}",
            "ats_platform": "smartrecruiters",
            "published_at": item.get("releasedDate"),
        })
    return results


def fetch_workable_jobs(company: Company, client: httpx.Client) -> list[dict]:
    token = company.ats_board_token
    if not token:
        return []
    url = f"https://apply.workable.com/api/v3/accounts/{token}/jobs"
    resp = client.post(url, json={"query": "", "location": [], "department": [], "worktype": []}, timeout=12.0)
    resp.raise_for_status()
    data = resp.json()
    results = []
    for item in data.get("results", []):
        shortcode = item.get("shortcode", "")
        loc_obj = item.get("location") or {}
        loc_str = ", ".join(filter(None, [loc_obj.get("city"), loc_obj.get("country")]))
        results.append({
            "source_code": "workable",
            "external_id": shortcode or str(item.get("id")),
            "title": item.get("title", ""),
            "location": loc_str,
            "work_mode": "remote" if item.get("remote") else "",
            "raw_type": item.get("type", ""),
            "description": f"{item.get('title', '')} {item.get('department', '')}",
            "apply_url": f"https://apply.workable.com/{token}/j/{shortcode}/",
            "ats_platform": "workable",
            "published_at": item.get("published"),
        })
    return results


def fetch_amazon_jobs(company: Company, client: httpx.Client) -> list[dict]:
    """Official public Amazon Jobs search.json endpoint (no API key required)."""
    loc_query = company.ats_board_token or "India"
    url = "https://www.amazon.jobs/en/search.json"
    resp = client.get(
        url,
        params={
            "base_query": "software engineer",
            "loc_query": loc_query,
            "result_limit": 25,
            "offset": 0,
            "sort": "recent",
        },
        timeout=15.0,
    )
    resp.raise_for_status()
    results = []
    for item in resp.json().get("jobs", []):
        job_path = item.get("job_path") or ""
        apply_url = f"https://www.amazon.jobs{job_path}" if job_path.startswith("/") else job_path
        desc = "\n".join(filter(None, [item.get("description"), item.get("basic_qualifications"), item.get("preferred_qualifications")]))
        results.append({
            "source_code": "company_careers",
            "external_id": f"amazon-{item.get('id')}",
            "title": item.get("title", ""),
            "location": item.get("normalized_location") or item.get("location") or loc_query,
            "description": desc,
            "apply_url": apply_url,
            "ats_platform": "amazon_jobs",
            "published_at": item.get("posted_date"),
        })
    return results


def fetch_atlassian_jobs(company: Company, client: httpx.Client) -> list[dict]:
    """Public Atlassian Careers listings JSON endpoint (no API key required)."""
    url = "https://www.atlassian.com/endpoint/careers/listings"
    resp = client.get(url, timeout=15.0)
    resp.raise_for_status()
    raw = resp.json()
    items = raw if isinstance(raw, list) else raw.get("listings", [])
    results = []
    for item in items:
        locs = item.get("locations") or ([item.get("location")] if item.get("location") else [])
        loc_str = ", ".join(str(l) for l in locs if l)
        # Prioritize India / Remote roles so Indian candidates get relevant listings
        if loc_str and not any(k in loc_str.lower() for k in ["india", "bengaluru", "bangalore", "remote", "anywhere", "apac"]):
            continue
        portal_post = item.get("portalJobPost") or {}
        apply_url = item.get("applyUrl") or portal_post.get("portalUrl") or item.get("hostedUrl") or f"https://www.atlassian.com/company/careers/details/{item.get('id')}"
        results.append({
            "source_code": "company_careers",
            "external_id": f"atlassian-{item.get('id')}",
            "title": item.get("title", ""),
            "location": loc_str or "India / Remote",
            "work_mode": "remote" if item.get("isRemote") else "",
            "description": item.get("overview") or item.get("description") or f"{item.get('title', '')} at Atlassian ({item.get('category', '')})",
            "apply_url": apply_url,
            "ats_platform": "atlassian_careers",
            "published_at": item.get("postedDate"),
        })
        if len(results) >= 25:
            break
    return results


def fetch_custom_career_jsonld_jobs(company: Company, client: httpx.Client) -> list[dict]:
    if not company.careers_url:
        return []
    resp = client.get(company.careers_url, timeout=12.0, follow_redirects=True)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "lxml")
    results = []
    for script in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(script.string or "{}")
        except Exception:
            continue
        items = data if isinstance(data, list) else [data]
        for node in items:
            if not isinstance(node, dict) or node.get("@type") != "JobPosting":
                continue
            loc = ""
            job_loc = node.get("jobLocation")
            if isinstance(job_loc, dict):
                addr = job_loc.get("address") or {}
                if isinstance(addr, dict):
                    loc = ", ".join(filter(None, [addr.get("addressLocality"), addr.get("addressRegion"), addr.get("addressCountry")]))
            results.append({
                "source_code": "company_careers",
                "external_id": str(node.get("identifier") or node.get("url") or node.get("title")),
                "title": node.get("title", ""),
                "location": loc,
                "raw_type": str(node.get("employmentType", "")),
                "description": node.get("description", ""),
                "apply_url": node.get("url") or company.careers_url,
                "ats_platform": "custom_jsonld",
                "published_at": node.get("datePosted"),
            })
    return results


def sync_company_jobs(company: Company, client: httpx.Client | None = None) -> tuple[int, int, str]:
    own_client = client is None
    if own_client:
        ensure_job_sources()
        client = httpx.Client(headers=HTTP_HEADERS, follow_redirects=True)
    fetchers = {
        "greenhouse": fetch_greenhouse_jobs,
        "lever": fetch_lever_jobs,
        "ashby": fetch_ashby_jobs,
        "smartrecruiters": fetch_smartrecruiters_jobs,
        "workable": fetch_workable_jobs,
        "amazon_jobs": fetch_amazon_jobs,
        "atlassian_careers": fetch_atlassian_jobs,
        "custom_jsonld": fetch_custom_career_jsonld_jobs,
    }
    fetcher = fetchers.get(company.ats_platform)
    if not fetcher:
        company.connector_status = "unsupported"
        company.last_checked_at = timezone.now()
        company.save(update_fields=["connector_status", "last_checked_at"])
        return 0, 0, "Unsupported ATS platform for automated scanning."

    src_code = "company_careers" if company.ats_platform == "custom_jsonld" else company.ats_platform
    source_obj = JobSource.objects.filter(code=src_code).first()

    try:
        items = fetcher(company, client)
        created_count = 0
        for item in items[:25]:
            if not item.get("apply_url") or not item.get("title"):
                continue
            _, created = save_normalized_job(item, company, source_obj)
            if created:
                created_count += 1
        company.connector_status = "active"
        company.last_error = ""
        company.last_checked_at = timezone.now()
        company.available_jobs_count = Job.objects.filter(company=company, is_active=True).count()
        company.save(update_fields=["connector_status", "last_error", "last_checked_at", "available_jobs_count"])
        if source_obj:
            source_obj.last_run_at = timezone.now()
            source_obj.last_tested_at = timezone.now()
            source_obj.total_jobs_discovered = Job.objects.filter(source=source_obj).count()
            source_obj.save(update_fields=["last_run_at", "last_tested_at", "total_jobs_discovered"])
        return created_count, len(items), ""
    except Exception as exc:
        company.connector_status = "error"
        company.last_error = str(exc)[:500]
        company.last_checked_at = timezone.now()
        company.save(update_fields=["connector_status", "last_error", "last_checked_at"])
        logger.warning("Company connector failed (%s): %s", company.name, exc)
        return 0, 0, str(exc)
    finally:
        if own_client:
            client.close()


# ==============================================================================
# Public Job API & Feed Connectors
# ==============================================================================

def sync_remotive_jobs(queries: list[str], client: httpx.Client) -> tuple[int, str]:
    source = JobSource.objects.filter(code="remotive").first()
    created_count = 0
    try:
        resp = client.get("https://remotive.com/api/remote-jobs", params={"category": "software-dev", "limit": 60}, timeout=15.0)
        resp.raise_for_status()
        jobs = resp.json().get("jobs", [])
        for item in jobs:
            comp = _get_or_create_company(item.get("company_name", "Remotive Employer"))
            _, created = save_normalized_job(
                {
                    "source_code": "remotive",
                    "external_id": str(item.get("id")),
                    "title": item.get("title", ""),
                    "location": item.get("candidate_required_location", "Remote"),
                    "work_mode": "remote",
                    "raw_type": item.get("job_type", ""),
                    "salary_text": item.get("salary", ""),
                    "description": item.get("description", ""),
                    "apply_url": item.get("url", ""),
                    "published_at": item.get("publication_date"),
                    "raw_metadata": {"tags": item.get("tags", [])},
                },
                comp,
                source,
            )
            if created:
                created_count += 1
        if source:
            source.last_run_at = timezone.now()
            source.last_tested_at = timezone.now()
            source.last_error = ""
            source.total_jobs_discovered = Job.objects.filter(source=source).count()
            source.save()
        return created_count, ""
    except Exception as exc:
        if source:
            source.last_error = str(exc)[:500]
            source.last_run_at = timezone.now()
            source.save()
        return created_count, str(exc)


def sync_arbeitnow_jobs(client: httpx.Client) -> tuple[int, str]:
    source = JobSource.objects.filter(code="arbeitnow").first()
    created_count = 0
    try:
        resp = client.get("https://www.arbeitnow.com/api/job-board-api", timeout=15.0)
        resp.raise_for_status()
        jobs = resp.json().get("data", [])[:60]
        for item in jobs:
            comp = _get_or_create_company(item.get("company_name", "Arbeitnow Employer"))
            _, created = save_normalized_job(
                {
                    "source_code": "arbeitnow",
                    "external_id": str(item.get("slug")),
                    "title": item.get("title", ""),
                    "location": item.get("location", ""),
                    "work_mode": "remote" if item.get("remote") else "",
                    "raw_type": " ".join(item.get("job_types") or []),
                    "description": item.get("description", ""),
                    "apply_url": item.get("url", ""),
                    "published_at": item.get("created_at"),
                    "raw_metadata": {"tags": item.get("tags", [])},
                },
                comp,
                source,
            )
            if created:
                created_count += 1
        if source:
            source.last_run_at = timezone.now()
            source.last_tested_at = timezone.now()
            source.last_error = ""
            source.total_jobs_discovered = Job.objects.filter(source=source).count()
            source.save()
        return created_count, ""
    except Exception as exc:
        if source:
            source.last_error = str(exc)[:500]
            source.last_run_at = timezone.now()
            source.save()
        return created_count, str(exc)


def sync_themuse_jobs(client: httpx.Client) -> tuple[int, str]:
    source = JobSource.objects.filter(code="themuse").first()
    created_count = 0
    try:
        resp = client.get(
            "https://www.themuse.com/api/public/jobs",
            params={"category": "Software Engineering", "level": "Entry Level", "page": 0},
            timeout=15.0,
        )
        resp.raise_for_status()
        for item in resp.json().get("results", [])[:40]:
            comp_name = (item.get("company") or {}).get("name", "The Muse Employer")
            comp = _get_or_create_company(comp_name)
            locs = ", ".join(l.get("name", "") for l in item.get("locations", []))
            apply_url = (item.get("refs") or {}).get("landing_page", "")
            if not apply_url:
                continue
            _, created = save_normalized_job(
                {
                    "source_code": "themuse",
                    "external_id": str(item.get("id")),
                    "title": item.get("name", ""),
                    "location": locs,
                    "description": item.get("contents", ""),
                    "apply_url": apply_url,
                    "published_at": item.get("publication_date"),
                },
                comp,
                source,
            )
            if created:
                created_count += 1
        if source:
            source.last_run_at = timezone.now()
            source.last_tested_at = timezone.now()
            source.last_error = ""
            source.total_jobs_discovered = Job.objects.filter(source=source).count()
            source.save()
        return created_count, ""
    except Exception as exc:
        if source:
            source.last_error = str(exc)[:500]
            source.last_run_at = timezone.now()
            source.save()
        return created_count, str(exc)


def sync_weworkremotely_rss(client: httpx.Client) -> tuple[int, str]:
    source = JobSource.objects.filter(code="weworkremotely_rss").first()
    created_count = 0
    try:
        resp = client.get("https://weworkremotely.com/remote-jobs.rss", timeout=15.0)
        resp.raise_for_status()
        feed = feedparser.parse(resp.text)
        for entry in feed.entries[:40]:
            full_title = entry.get("title", "")
            if ":" in full_title:
                comp_name, job_title = [p.strip() for p in full_title.split(":", 1)]
            else:
                comp_name, job_title = "Remote Employer", full_title
            comp = _get_or_create_company(comp_name)
            _, created = save_normalized_job(
                {
                    "source_code": "weworkremotely_rss",
                    "external_id": entry.get("id") or entry.get("link"),
                    "title": job_title,
                    "location": "Remote",
                    "work_mode": "remote",
                    "description": entry.get("summary", ""),
                    "apply_url": entry.get("link", ""),
                },
                comp,
                source,
            )
            if created:
                created_count += 1
        if source:
            source.last_run_at = timezone.now()
            source.last_tested_at = timezone.now()
            source.last_error = ""
            source.total_jobs_discovered = Job.objects.filter(source=source).count()
            source.save()
        return created_count, ""
    except Exception as exc:
        if source:
            source.last_error = str(exc)[:500]
            source.last_run_at = timezone.now()
            source.save()
        return created_count, str(exc)


def sync_adzuna_jobs(queries: list[str], client: httpx.Client) -> tuple[int, str]:
    if not (settings.ADZUNA_APP_ID and settings.ADZUNA_APP_KEY):
        return 0, "ADZUNA_APP_ID / ADZUNA_APP_KEY not configured."
    source = JobSource.objects.filter(code="adzuna").first()
    created_count = 0
    try:
        query = " OR ".join(queries[:3]) or "software engineer python"
        country = settings.ADZUNA_COUNTRY or "in"
        resp = client.get(
            f"https://api.adzuna.com/v1/api/jobs/{country}/search/1",
            params={
                "app_id": settings.ADZUNA_APP_ID,
                "app_key": settings.ADZUNA_APP_KEY,
                "what": query,
                "results_per_page": 30,
            },
            timeout=15.0,
        )
        resp.raise_for_status()
        for item in resp.json().get("results", []):
            comp_name = (item.get("company") or {}).get("display_name", "Employer")
            comp = _get_or_create_company(comp_name)
            loc = (item.get("location") or {}).get("display_name", "India")
            _, created = save_normalized_job(
                {
                    "source_code": "adzuna",
                    "external_id": str(item.get("id")),
                    "title": item.get("title", ""),
                    "location": loc,
                    "description": item.get("description", ""),
                    "apply_url": item.get("redirect_url", ""),
                    "published_at": item.get("created"),
                },
                comp,
                source,
            )
            if created:
                created_count += 1
        if source:
            source.last_run_at = timezone.now()
            source.last_tested_at = timezone.now()
            source.last_error = ""
            source.total_jobs_discovered = Job.objects.filter(source=source).count()
            source.save()
        return created_count, ""
    except Exception as exc:
        if source:
            source.last_error = str(exc)[:500]
            source.save()
        return created_count, str(exc)


def sync_hn_who_is_hiring_jobs(client: httpx.Client) -> tuple[int, str]:
    """
    Scan the latest Y Combinator / Hacker News 'Ask HN: Who is hiring?' thread
    via the official public Algolia HN Search API (zero API key required).
    Extracts direct company ATS/career links (Greenhouse/Lever/Ashby/etc.) when present.
    """
    source = JobSource.objects.filter(code="hn_who_is_hiring").first()
    created_count = 0
    try:
        search_resp = client.get(
            "https://hn.algolia.com/api/v1/search_by_date",
            params={"tags": "story,author_whoishiring", "query": "Who is hiring", "hitsPerPage": 3},
            timeout=15.0,
        )
        search_resp.raise_for_status()
        hits = search_resp.json().get("hits", [])
        story_id = None
        for h in hits:
            if "who is hiring" in (h.get("title") or "").lower():
                story_id = h.get("objectID")
                break
        if not story_id:
            return 0, "No recent 'Who is hiring' thread found."

        item_resp = client.get(
            "https://hn.algolia.com/api/v1/search",
            params={"tags": f"comment,story_{story_id}", "hitsPerPage": 80},
            timeout=18.0,
        )
        item_resp.raise_for_status()
        comments = item_resp.json().get("hits", [])

        url_re = re.compile(r"https?://[^\s<>\"')]+", re.I)
        for c in comments:
            raw_html = c.get("comment_text") or ""
            if not raw_html or len(raw_html) < 40:
                continue
            plain = BeautifulSoup(raw_html, "lxml").get_text(" ", strip=True)
            # First line is typically "Company | Role | Location | Remote"
            first_line = plain.split("  ")[0][:200]
            parts = [p.strip() for p in first_line.split("|") if p.strip()]
            comp_name = (parts[0] if parts else "YC / HN Startup")[:120]
            title = (parts[1] if len(parts) > 1 else "Software Engineer")[:200]
            loc = (parts[2] if len(parts) > 2 else ("Remote" if "remote" in plain.lower() else "Global"))[:180]

            # Prefer direct ATS / careers link inside comment
            found_urls = url_re.findall(plain)
            apply_url = ""
            for u in found_urls:
                if any(k in u.lower() for k in ["greenhouse", "lever", "ashby", "workable", "smartrecruiters", "workatastartup", "career", "jobs", "apply"]):
                    apply_url = u.rstrip(".,;")
                    break
            if not apply_url and found_urls:
                apply_url = found_urls[0].rstrip(".,;")
            if not apply_url:
                apply_url = f"https://news.ycombinator.com/item?id={c.get('objectID')}"

            comp = _get_or_create_company(comp_name)
            _, created = save_normalized_job(
                {
                    "source_code": "hn_who_is_hiring",
                    "external_id": str(c.get("objectID")),
                    "title": title,
                    "location": loc,
                    "work_mode": "remote" if "remote" in plain.lower() else "",
                    "description": plain,
                    "apply_url": apply_url,
                    "published_at": c.get("created_at"),
                },
                comp,
                source,
            )
            if created:
                created_count += 1

        if source:
            source.last_run_at = timezone.now()
            source.last_tested_at = timezone.now()
            source.last_error = ""
            source.total_jobs_discovered = Job.objects.filter(source=source).count()
            source.save()
        return created_count, ""
    except Exception as exc:
        if source:
            source.last_error = str(exc)[:500]
            source.last_run_at = timezone.now()
            source.save()
        return created_count, str(exc)


def sync_jobicy_jobs(client: httpx.Client) -> tuple[int, str]:
    source = JobSource.objects.filter(code="jobicy").first()
    created_count = 0
    try:
        resp = client.get(
            "https://jobicy.com/api/v2/remote-jobs",
            params={"count": 50, "industry": "engineering"},
            timeout=15.0,
        )
        resp.raise_for_status()
        for item in resp.json().get("jobs", []):
            comp = _get_or_create_company(item.get("companyName", "Jobicy Employer"))
            sal_text = ""
            if item.get("annualSalaryMin") or item.get("annualSalaryMax"):
                curr = item.get("salaryCurrency", "")
                sal_text = f"{curr} {item.get('annualSalaryMin', '')}-{item.get('annualSalaryMax', '')}".strip(" -")
            _, created = save_normalized_job(
                {
                    "source_code": "jobicy",
                    "external_id": str(item.get("id")),
                    "title": item.get("jobTitle", ""),
                    "location": item.get("jobGeo", "Remote"),
                    "work_mode": "remote",
                    "raw_type": ", ".join(item.get("jobType") or []) if isinstance(item.get("jobType"), list) else str(item.get("jobType") or ""),
                    "salary_text": sal_text,
                    "description": item.get("jobDescription") or item.get("jobExcerpt", ""),
                    "apply_url": item.get("url", ""),
                    "published_at": item.get("pubDate"),
                },
                comp,
                source,
            )
            if created:
                created_count += 1
        if source:
            source.last_run_at = timezone.now()
            source.last_tested_at = timezone.now()
            source.last_error = ""
            source.total_jobs_discovered = Job.objects.filter(source=source).count()
            source.save()
        return created_count, ""
    except Exception as exc:
        if source:
            source.last_error = str(exc)[:500]
            source.last_run_at = timezone.now()
            source.save()
        return created_count, str(exc)


def sync_himalayas_jobs(client: httpx.Client) -> tuple[int, str]:
    source = JobSource.objects.filter(code="himalayas").first()
    created_count = 0
    try:
        resp = client.get("https://himalayas.app/jobs/api", params={"limit": 50}, timeout=15.0)
        resp.raise_for_status()
        for item in resp.json().get("jobs", []):
            comp = _get_or_create_company(item.get("companyName", "Himalayas Employer"))
            locs = ", ".join(item.get("locationRestrictions") or []) or "Remote"
            sal_text = ""
            if item.get("minSalary") or item.get("maxSalary"):
                curr = item.get("currency", "USD")
                sal_text = f"{curr} {item.get('minSalary', '')}-{item.get('maxSalary', '')}".strip(" -")
            apply_url = item.get("applicationLink") or item.get("guid") or ""
            if not apply_url:
                continue
            _, created = save_normalized_job(
                {
                    "source_code": "himalayas",
                    "external_id": str(item.get("guid") or apply_url),
                    "title": item.get("title", ""),
                    "location": locs,
                    "work_mode": "remote",
                    "salary_text": sal_text,
                    "description": item.get("description") or item.get("excerpt", ""),
                    "apply_url": apply_url,
                    "published_at": item.get("pubDate"),
                },
                comp,
                source,
            )
            if created:
                created_count += 1
        if source:
            source.last_run_at = timezone.now()
            source.last_tested_at = timezone.now()
            source.last_error = ""
            source.total_jobs_discovered = Job.objects.filter(source=source).count()
            source.save()
        return created_count, ""
    except Exception as exc:
        if source:
            source.last_error = str(exc)[:500]
            source.last_run_at = timezone.now()
            source.save()
        return created_count, str(exc)


def sync_remoteok_jobs(client: httpx.Client) -> tuple[int, str]:
    source = JobSource.objects.filter(code="remoteok").first()
    created_count = 0
    try:
        resp = client.get(
            "https://remoteok.com/api",
            headers={"User-Agent": "JobPilot-Agent/1.0", "Accept": "application/json"},
            timeout=15.0,
        )
        resp.raise_for_status()
        items = resp.json()
        for item in (items if isinstance(items, list) else [])[:60]:
            if not isinstance(item, dict) or not item.get("position"):
                continue
            comp = _get_or_create_company(item.get("company", "RemoteOK Employer"))
            sal_text = ""
            if item.get("salary_min") or item.get("salary_max"):
                sal_text = f"USD {item.get('salary_min', '')}-{item.get('salary_max', '')}".strip(" -")
            apply_url = item.get("apply_url") or item.get("url") or ""
            if not apply_url:
                continue
            _, created = save_normalized_job(
                {
                    "source_code": "remoteok",
                    "external_id": str(item.get("id") or apply_url),
                    "title": item.get("position", ""),
                    "location": item.get("location") or "Remote",
                    "work_mode": "remote",
                    "salary_text": sal_text,
                    "description": item.get("description", ""),
                    "apply_url": apply_url,
                    "published_at": item.get("date"),
                },
                comp,
                source,
            )
            if created:
                created_count += 1
        if source:
            source.last_run_at = timezone.now()
            source.last_tested_at = timezone.now()
            source.last_error = ""
            source.total_jobs_discovered = Job.objects.filter(source=source).count()
            source.save()
        return created_count, ""
    except Exception as exc:
        if source:
            source.last_error = str(exc)[:500]
            source.last_run_at = timezone.now()
            source.save()
        return created_count, str(exc)


def _detect_origin_portal(via_text: str, apply_url: str, fallback_code: str) -> str:
    """Attribute aggregated job listings back to their originating Indian/global portal."""
    combined = f"{via_text} {apply_url}".lower()
    mapping = [
        ("naukri", "naukri"),
        ("linkedin", "linkedin"),
        ("indeed", "indeed"),
        ("internshala", "internshala"),
        ("wellfound", "wellfound"),
        ("angellist", "wellfound"),
        ("instahyre", "instahyre"),
        ("workatastartup", "ycombinator"),
        ("y combinator", "ycombinator"),
        ("ycombinator", "ycombinator"),
        ("cutshort", "cutshort"),
        ("hirist", "hirist"),
        ("foundit", "foundit"),
        ("monsterindia", "foundit"),
        ("glassdoor", "glassdoor"),
        ("freshersworld", "freshersworld"),
        ("timesjobs", "timesjobs"),
        ("shine.com", "shine"),
        ("apna", "apna"),
    ]
    for needle, code in mapping:
        if needle in combined:
            return code
    return fallback_code


def sync_jsearch_jobs(queries: list[str], location_hint: str, client: httpx.Client) -> tuple[int, str]:
    """
    Authorized JSearch (RapidAPI / Google for Jobs) connector for India.
    Surfaces real listings from Naukri, LinkedIn, Indeed, Internshala, Wellfound,
    Instahyre, Glassdoor, YC, and company career websites inside Discover Jobs.
    """
    if not settings.RAPIDAPI_JSEARCH_KEY:
        return 0, "RAPIDAPI_JSEARCH_KEY not configured."
    source = JobSource.objects.filter(code="jsearch").first()
    created_count = 0
    try:
        role_q = (queries[0] if queries else "Software Engineer Fresher")
        search_terms = [
            f"{role_q} in {location_hint or 'India'}",
            "Software Engineer Fresher OR Graduate in India",
        ]
        headers = {
            "X-RapidAPI-Key": settings.RAPIDAPI_JSEARCH_KEY,
            "X-RapidAPI-Host": "jsearch.p.rapidapi.com",
        }
        for q_str in search_terms:
            resp = client.get(
                "https://jsearch.p.rapidapi.com/search",
                headers=headers,
                params={"query": q_str, "page": "1", "num_pages": "1", "country": "in"},
                timeout=20.0,
            )
            resp.raise_for_status()
            for item in resp.json().get("data", []):
                apply_url = item.get("job_apply_link") or item.get("job_google_link") or ""
                if not apply_url:
                    continue
                pub = item.get("job_publisher") or ""
                origin_code = _detect_origin_portal(pub, apply_url, "jsearch")
                origin_source = JobSource.objects.filter(code=origin_code).first() or source
                comp = _get_or_create_company(
                    item.get("employer_name", "Employer"),
                    website=item.get("employer_website") or "",
                )
                loc = ", ".join(filter(None, [item.get("job_city"), item.get("job_state"), item.get("job_country") or "India"]))
                sal_text = ""
                if item.get("job_min_salary") or item.get("job_max_salary"):
                    curr = item.get("job_salary_currency") or "INR"
                    sal_text = f"{curr} {item.get('job_min_salary', '')}-{item.get('job_max_salary', '')}".strip(" -")
                _, created = save_normalized_job(
                    {
                        "source_code": origin_code,
                        "external_id": str(item.get("job_id") or apply_url),
                        "title": item.get("job_title", ""),
                        "location": loc,
                        "work_mode": "remote" if item.get("job_is_remote") else "",
                        "raw_type": str(item.get("job_employment_type") or ""),
                        "salary_text": sal_text,
                        "description": item.get("job_description", ""),
                        "apply_url": apply_url,
                        "published_at": item.get("job_posted_at_datetime_utc"),
                        "raw_metadata": {"publisher": pub, "aggregator": "jsearch"},
                    },
                    comp,
                    origin_source,
                )
                if created:
                    created_count += 1
        if source:
            source.last_run_at = timezone.now()
            source.last_tested_at = timezone.now()
            source.last_error = ""
            source.total_jobs_discovered = Job.objects.filter(raw_metadata__aggregator="jsearch").count()
            source.save()
        return created_count, ""
    except Exception as exc:
        if source:
            source.last_error = str(exc)[:500]
            source.last_run_at = timezone.now()
            source.save()
        return created_count, str(exc)


def sync_serpapi_jobs(queries: list[str], location_hint: str, client: httpx.Client) -> tuple[int, str]:
    """
    Authorized SerpAPI Google Jobs connector for India.
    Indexes real postings from Naukri, LinkedIn, Indeed, Internshala, Wellfound,
    Instahyre, Foundit, Glassdoor, YC & company career sites directly into Discover Jobs.
    """
    if not settings.SERPAPI_KEY:
        return 0, "SERPAPI_KEY not configured."
    source = JobSource.objects.filter(code="serpapi_jobs").first()
    created_count = 0
    try:
        role_q = (queries[0] if queries else "software engineer fresher")
        loc_q = f"{location_hint}, India" if location_hint and "india" not in location_hint.lower() else (location_hint or "India")
        resp = client.get(
            "https://serpapi.com/search.json",
            params={
                "engine": "google_jobs",
                "q": role_q,
                "location": loc_q,
                "hl": "en",
                "gl": "in",
                "api_key": settings.SERPAPI_KEY,
            },
            timeout=20.0,
        )
        resp.raise_for_status()
        for item in resp.json().get("jobs_results", []):
            apply_opts = item.get("apply_options") or []
            apply_url = ""
            via = item.get("via") or ""
            if apply_opts:
                # Prefer direct ATS/company link if present, otherwise first apply option
                direct = next(
                    (o for o in apply_opts if any(k in (o.get("link") or "").lower() for k in ["greenhouse", "lever", "ashby", "workable", "smartrecruiters"])),
                    apply_opts[0],
                )
                apply_url = direct.get("link") or ""
                via = via or direct.get("title") or ""
            if not apply_url:
                continue
            origin_code = _detect_origin_portal(via, apply_url, "serpapi_jobs")
            origin_source = JobSource.objects.filter(code=origin_code).first() or source
            comp = _get_or_create_company(item.get("company_name", "Employer"))
            sal_text = (item.get("detected_extensions") or {}).get("salary", "")
            _, created = save_normalized_job(
                {
                    "source_code": origin_code,
                    "external_id": str(item.get("job_id") or apply_url),
                    "title": item.get("title", ""),
                    "location": item.get("location", "India"),
                    "work_mode": "remote" if "remote" in str(item.get("detected_extensions") or "").lower() else "",
                    "raw_type": (item.get("detected_extensions") or {}).get("schedule_type", ""),
                    "salary_text": sal_text,
                    "description": item.get("description", ""),
                    "apply_url": apply_url,
                    "raw_metadata": {"via": via, "aggregator": "serpapi_jobs"},
                },
                comp,
                origin_source,
            )
            if created:
                created_count += 1
        if source:
            source.last_run_at = timezone.now()
            source.last_tested_at = timezone.now()
            source.last_error = ""
            source.total_jobs_discovered = Job.objects.filter(raw_metadata__aggregator="serpapi_jobs").count()
            source.save()
        return created_count, ""
    except Exception as exc:
        if source:
            source.last_error = str(exc)[:500]
            source.last_run_at = timezone.now()
            source.save()
        return created_count, str(exc)


def sync_jooble_jobs(queries: list[str], location_hint: str, client: httpx.Client) -> tuple[int, str]:
    """Authorized Jooble India API connector."""
    api_key = getattr(settings, "JOOBLE_API_KEY", "")
    if not api_key:
        return 0, "JOOBLE_API_KEY not configured."
    source = JobSource.objects.filter(code="jooble").first()
    created_count = 0
    try:
        keywords = " ".join(queries[:1]) or "software engineer fresher"
        resp = client.post(
            f"https://jooble.org/api/{api_key}",
            json={"keywords": keywords, "location": location_hint or "India", "page": 1},
            timeout=15.0,
        )
        resp.raise_for_status()
        for item in resp.json().get("jobs", []):
            apply_url = item.get("link") or ""
            if not apply_url:
                continue
            origin_code = _detect_origin_portal(item.get("source") or "", apply_url, "jooble")
            origin_source = JobSource.objects.filter(code=origin_code).first() or source
            comp = _get_or_create_company(item.get("company", "Employer"))
            _, created = save_normalized_job(
                {
                    "source_code": origin_code,
                    "external_id": str(item.get("id") or apply_url),
                    "title": item.get("title", ""),
                    "location": item.get("location", "India"),
                    "salary_text": item.get("salary", ""),
                    "description": item.get("snippet", ""),
                    "apply_url": apply_url,
                    "published_at": item.get("updated"),
                    "raw_metadata": {"source_site": item.get("source", ""), "aggregator": "jooble"},
                },
                comp,
                origin_source,
            )
            if created:
                created_count += 1
        if source:
            source.last_run_at = timezone.now()
            source.last_tested_at = timezone.now()
            source.last_error = ""
            source.total_jobs_discovered = Job.objects.filter(raw_metadata__aggregator="jooble").count()
            source.save()
        return created_count, ""
    except Exception as exc:
        if source:
            source.last_error = str(exc)[:500]
            source.last_run_at = timezone.now()
            source.save()
        return created_count, str(exc)


def sync_careerjet_jobs(queries: list[str], location_hint: str, client: httpx.Client) -> tuple[int, str]:
    """Authorized Careerjet India (en_IN) API connector."""
    api_key = getattr(settings, "CAREERJET_API_KEY", "")
    if not api_key:
        return 0, "CAREERJET_API_KEY not configured."
    source = JobSource.objects.filter(code="careerjet").first()
    created_count = 0
    try:
        keywords = " ".join(queries[:1]) or "software engineer"
        resp = client.get(
            "https://search.api.careerjet.net/v4/query",
            auth=(api_key, ""),
            params={
                "locale_code": getattr(settings, "CAREERJET_LOCALE", "en_IN"),
                "keywords": keywords,
                "location": location_hint or "India",
                "user_ip": "127.0.0.1",
                "user_agent": HTTP_HEADERS["User-Agent"],
                "page_size": 30,
            },
            timeout=15.0,
        )
        resp.raise_for_status()
        for item in resp.json().get("jobs", []):
            apply_url = item.get("url") or ""
            if not apply_url:
                continue
            origin_code = _detect_origin_portal(item.get("site") or "", apply_url, "careerjet")
            origin_source = JobSource.objects.filter(code=origin_code).first() or source
            comp = _get_or_create_company(item.get("company", "Employer"))
            _, created = save_normalized_job(
                {
                    "source_code": origin_code,
                    "external_id": apply_url[:240],
                    "title": item.get("title", ""),
                    "location": item.get("locations", "India"),
                    "salary_text": item.get("salary", ""),
                    "description": item.get("description", ""),
                    "apply_url": apply_url,
                    "raw_metadata": {"site": item.get("site", ""), "aggregator": "careerjet"},
                },
                comp,
                origin_source,
            )
            if created:
                created_count += 1
        if source:
            source.last_run_at = timezone.now()
            source.last_tested_at = timezone.now()
            source.last_error = ""
            source.total_jobs_discovered = Job.objects.filter(raw_metadata__aggregator="careerjet").count()
            source.save()
        return created_count, ""
    except Exception as exc:
        if source:
            source.last_error = str(exc)[:500]
            source.last_run_at = timezone.now()
            source.save()
        return created_count, str(exc)


def run_broad_discovery(user, max_companies: int = 12) -> dict[str, Any]:
    """
    Execute fast, balanced internet-wide job discovery:
    1. Public no-key job APIs FIRST (YC / HN Who is Hiring, Remotive, Arbeitnow,
       Jobicy, Himalayas, RemoteOK, We Work Remotely RSS) so results are diverse
       instead of stalled on one huge Greenhouse board.
    2. Configured India multi-portal APIs (JSearch, SerpAPI, Adzuna, Jooble, Careerjet).
    3. Balanced rotation across real scannable company ATS boards (Ashby, Lever,
       SmartRecruiters, Workable, Greenhouse, JSON-LD).
    """
    ensure_job_sources()
    ensure_seed_companies()

    from apps.candidates.models import CandidateProfile

    profile = CandidateProfile.objects.filter(user=user).first()
    prefs = getattr(user, "preferences", None)
    skill_names = list(profile.skills.values_list("canonical_name", flat=True)) if profile else []
    preferred_roles = prefs.preferred_roles if prefs else []
    related_roles = expand_related_roles(skill_names, preferred_roles)
    location_hint = (prefs.primary_location if prefs and prefs.primary_location else "India")

    report: dict[str, Any] = {
        "queries_used": related_roles[:8],
        "new_jobs": 0,
        "sources": {},
        "companies_checked": 0,
        "errors": [],
    }

    with httpx.Client(headers=HTTP_HEADERS, follow_redirects=True) as client:
        enabled = set(JobSource.objects.filter(is_enabled=True).values_list("code", flat=True))

        # 1. Public APIs & YC/HN feed FIRST (fast, diverse, zero API key)
        if "hn_who_is_hiring" in enabled:
            c, err = sync_hn_who_is_hiring_jobs(client)
            report["sources"]["hn_who_is_hiring"] = {"new_jobs": c, "error": err}
            report["new_jobs"] += c

        if "remotive" in enabled:
            c, err = sync_remotive_jobs(related_roles, client)
            report["sources"]["remotive"] = {"new_jobs": c, "error": err}
            report["new_jobs"] += c

        if "arbeitnow" in enabled:
            c, err = sync_arbeitnow_jobs(client)
            report["sources"]["arbeitnow"] = {"new_jobs": c, "error": err}
            report["new_jobs"] += c

        if "jobicy" in enabled:
            c, err = sync_jobicy_jobs(client)
            report["sources"]["jobicy"] = {"new_jobs": c, "error": err}
            report["new_jobs"] += c

        if "himalayas" in enabled:
            c, err = sync_himalayas_jobs(client)
            report["sources"]["himalayas"] = {"new_jobs": c, "error": err}
            report["new_jobs"] += c

        if "remoteok" in enabled:
            c, err = sync_remoteok_jobs(client)
            report["sources"]["remoteok"] = {"new_jobs": c, "error": err}
            report["new_jobs"] += c

        if "weworkremotely_rss" in enabled:
            c, err = sync_weworkremotely_rss(client)
            report["sources"]["weworkremotely_rss"] = {"new_jobs": c, "error": err}
            report["new_jobs"] += c

        # 2. Authorized Multi-Portal India Aggregator APIs (pull Naukri, LinkedIn, Indeed,
        #    Internshala, Wellfound, Instahyre, YC, Cutshort, Hirist, Foundit, Glassdoor!)
        if "jsearch" in enabled and settings.RAPIDAPI_JSEARCH_KEY:
            c, err = sync_jsearch_jobs(related_roles, location_hint, client)
            report["sources"]["jsearch"] = {"new_jobs": c, "error": err}
            report["new_jobs"] += c

        if "serpapi_jobs" in enabled and settings.SERPAPI_KEY:
            c, err = sync_serpapi_jobs(related_roles, location_hint, client)
            report["sources"]["serpapi_jobs"] = {"new_jobs": c, "error": err}
            report["new_jobs"] += c

        if "adzuna" in enabled and settings.ADZUNA_APP_ID and settings.ADZUNA_APP_KEY:
            c, err = sync_adzuna_jobs(related_roles, client)
            report["sources"]["adzuna"] = {"new_jobs": c, "error": err}
            report["new_jobs"] += c

        if "jooble" in enabled and getattr(settings, "JOOBLE_API_KEY", ""):
            c, err = sync_jooble_jobs(related_roles, location_hint, client)
            report["sources"]["jooble"] = {"new_jobs": c, "error": err}
            report["new_jobs"] += c

        if "careerjet" in enabled and getattr(settings, "CAREERJET_API_KEY", ""):
            c, err = sync_careerjet_jobs(related_roles, location_hint, client)
            report["sources"]["careerjet"] = {"new_jobs": c, "error": err}
            report["new_jobs"] += c

        # 3. Balanced rotation across real scannable ATS boards + Big Tech public career endpoints
        per_ats = max(2, max_companies // 5)
        selected_companies: list[Company] = []
        for ats_name in ["amazon_jobs", "atlassian_careers", "ashby", "lever", "smartrecruiters", "workable", "greenhouse", "custom_jsonld"]:
            batch = list(
                Company.objects.filter(ats_platform=ats_name)
                .exclude(connector_status__in=["paused", "error"])
                .order_by("last_checked_at")[:per_ats]
            )
            selected_companies.extend(batch)
        for company in selected_companies[:max_companies]:
            created, total, err = sync_company_jobs(company, client=client)
            report["companies_checked"] += 1
            report["new_jobs"] += created
            if err:
                report["errors"].append(f"{company.name}: {err}")

    return report


def check_job_is_still_accepting(job: Job) -> tuple[bool, str]:
    """Verify before applying that the target job posting URL has not expired (404/410/closed text)."""
    if not job.is_active:
        return False, "Job is marked inactive in JobPilot."
    try:
        with httpx.Client(headers=HTTP_HEADERS, follow_redirects=True, timeout=8.0) as client:
            resp = client.get(job.apply_url)
            if resp.status_code in {404, 410}:
                job.is_active = False
                job.save(update_fields=["is_active"])
                return False, f"Job posting returned HTTP {resp.status_code} (expired)."
            body_low = resp.text[:15000].lower()
            closed_markers = [
                "this job is no longer available",
                "position has been filled",
                "no longer accepting applications",
                "job posting has expired",
            ]
            if any(m in body_low for m in closed_markers):
                job.is_active = False
                job.save(update_fields=["is_active"])
                return False, "Job posting states it is no longer accepting applications."
            job.last_verified_active_at = timezone.now()
            job.save(update_fields=["last_verified_active_at"])
            return True, "Active"
    except Exception as exc:
        # Network timeout should not falsely mark job expired; allow browser attempt to check
        return True, f"Live pre-check skipped ({exc}); browser adapter will verify."
