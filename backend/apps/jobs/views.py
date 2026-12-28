from datetime import timedelta
from django.db.models import OuterRef, Q, Subquery
from django.utils import timezone
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.applications.models import Application
from apps.matching.models import JobMatch
from .models import Job, SavedJob
from .serializers import JobDetailSerializer, JobListSerializer


class JobListView(generics.ListAPIView):
    serializer_class = JobListSerializer

    def get_queryset(self):
        qs = Job.objects.select_related("company", "source").filter(is_active=True)
        params = self.request.query_params

        q = (params.get("q") or params.get("search") or "").strip()
        if q:
            qs = qs.filter(
                Q(title__icontains=q)
                | Q(description__icontains=q)
                | Q(company__name__icontains=q)
                | Q(location__icontains=q)
            )

        country = (params.get("country") or "").strip()
        if country:
            qs = qs.filter(Q(country__icontains=country) | Q(location__icontains=country))

        city = (params.get("city") or "").strip()
        if city:
            qs = qs.filter(Q(city__icontains=city) | Q(location__icontains=city))

        work_mode = (params.get("work_mode") or "").strip()
        if work_mode:
            qs = qs.filter(work_mode=work_mode)

        employment_type = (params.get("employment_type") or "").strip()
        if employment_type:
            qs = qs.filter(employment_type=employment_type)

        experience_level = (params.get("experience_level") or "").strip()
        if experience_level:
            qs = qs.filter(experience_level=experience_level)

        company = (params.get("company") or "").strip()
        if company:
            qs = qs.filter(company__name__icontains=company)

        industry = (params.get("industry") or "").strip()
        if industry:
            qs = qs.filter(company__industry__icontains=industry)

        source_code = (params.get("source_code") or "").strip()
        if source_code:
            qs = qs.filter(source_code=source_code)

        skill = (params.get("skill") or "").strip()
        if skill:
            qs = qs.filter(Q(skills_required__icontains=skill) | Q(description__icontains=skill))

        posted_days = params.get("posted_days")
        if posted_days and str(posted_days).isdigit():
            cutoff = timezone.now() - timedelta(days=int(posted_days))
            qs = qs.filter(published_at__gte=cutoff)

        min_salary = params.get("min_salary_lpa")
        if min_salary:
            try:
                qs = qs.filter(salary_max_lpa__gte=float(min_salary))
            except ValueError:
                pass

        # Exclude ignored jobs unless requested
        include_ignored = params.get("include_ignored") == "true"
        if not include_ignored:
            ignored_ids = SavedJob.objects.filter(user=self.request.user, state="ignored").values_list("job_id", flat=True)
            qs = qs.exclude(id__in=ignored_ids)

        saved_state = params.get("saved_state")
        if saved_state in {"saved", "shortlisted", "ignored"}:
            s_ids = SavedJob.objects.filter(user=self.request.user, state=saved_state).values_list("job_id", flat=True)
            qs = qs.filter(id__in=s_ids)

        # Annotate user's match score for sorting/filtering
        user_match_sq = JobMatch.objects.filter(user=self.request.user, job=OuterRef("pk")).values("overall_score")[:1]
        qs = qs.annotate(user_match_score=Subquery(user_match_sq))

        min_match = params.get("min_match")
        if min_match:
            try:
                qs = qs.filter(user_match_score__gte=float(min_match))
            except ValueError:
                pass

        if params.get("recommended") == "true":
            qs = qs.filter(user_match_score__gte=65.0)

        sort = params.get("sort", "-match")
        if sort == "-match":
            qs = qs.order_by("-user_match_score", "-published_at", "-discovered_at")
        elif sort == "-published":
            qs = qs.order_by("-published_at", "-discovered_at")
        elif sort == "title":
            qs = qs.order_by("title")
        return qs

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        return ctx

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        items = page if page is not None else list(queryset)
        job_ids = [j.id for j in items]

        match_map = {
            m.job_id: m
            for m in JobMatch.objects.filter(user=request.user, job_id__in=job_ids)
        }
        saved_map = {
            s.job_id: s.state
            for s in SavedJob.objects.filter(user=request.user, job_id__in=job_ids)
        }
        app_map = {
            a.job_id: a
            for a in Application.objects.filter(user=request.user, job_id__in=job_ids)
        }

        ctx = self.get_serializer_context()
        ctx.update({"match_map": match_map, "saved_map": saved_map, "app_map": app_map})
        serializer = self.get_serializer(items, many=True, context=ctx)
        if page is not None:
            return self.get_paginated_response(serializer.data)
        return Response(serializer.data)


class JobDetailView(generics.RetrieveAPIView):
    serializer_class = JobDetailSerializer
    queryset = Job.objects.select_related("company", "source").all()


class JobActionStateView(APIView):
    def post(self, request, pk):
        job = generics.get_object_or_404(Job, pk=pk)
        state = request.data.get("state")
        if state == "clear":
            SavedJob.objects.filter(user=request.user, job=job).delete()
            return Response({"state": None})
        if state not in {"saved", "shortlisted", "ignored"}:
            return Response({"detail": "Invalid state. Use saved, shortlisted, ignored, or clear."}, status=status.HTTP_400_BAD_REQUEST)
        obj, _ = SavedJob.objects.update_or_create(
            user=request.user,
            job=job,
            defaults={"state": state, "notes": request.data.get("notes", "")},
        )
        return Response({"state": obj.state, "notes": obj.notes})


class PortalSearchLinksView(APIView):
    """
    Generate smart, resume-personalized search URLs for major Indian & global job portals
    that require user login / anti-bot compliance (no unauthorized scraping).
    """

    def get(self, request):
        from urllib.parse import quote_plus
        from apps.candidates.models import CandidateProfile

        profile = CandidateProfile.objects.filter(user=request.user).first()
        prefs = getattr(request.user, "preferences", None)
        skills = list(profile.skills.values_list("canonical_name", flat=True)[:3]) if profile else []
        role_hint = " ".join(skills[:2]) + " software engineer" if skills else "software engineer fresher"
        role_hint = role_hint.strip()
        loc_hint = (prefs.primary_location if prefs and prefs.primary_location else "India").strip()

        q = quote_plus(role_hint)
        q_slug = "-".join(role_hint.lower().split()[:4])
        loc_q = quote_plus(loc_hint)
        loc_slug = "-".join(loc_hint.lower().split()[:2])

        portals = [
            {
                "code": "naukri",
                "name": "Naukri.com",
                "region": "India",
                "url": f"https://www.naukri.com/{q_slug}-jobs-in-{loc_slug}",
                "note": "India's largest job board (OTP/login gated)",
            },
            {
                "code": "linkedin",
                "name": "LinkedIn Jobs",
                "region": "India & Global",
                "url": f"https://www.linkedin.com/jobs/search/?keywords={q}&location={loc_q}&f_E=1%2C2",
                "note": "Entry-level & fresher roles (Easy Apply)",
            },
            {
                "code": "indeed",
                "name": "Indeed India",
                "region": "India",
                "url": f"https://in.indeed.com/jobs?q={q}&l={loc_q}",
                "note": "Direct employer & aggregator roles",
            },
            {
                "code": "wellfound",
                "name": "Wellfound",
                "region": "Startups",
                "url": f"https://wellfound.com/jobs",
                "note": "Startup engineering & fresher jobs",
            },
            {
                "code": "internshala",
                "name": "Internshala",
                "region": "India Freshers",
                "url": f"https://internshala.com/jobs/{q_slug}-jobs/",
                "note": "Internships & fresher tech jobs in India",
            },
            {
                "code": "instahyre",
                "name": "Instahyre",
                "region": "India Tech",
                "url": "https://www.instahyre.com/search-jobs/",
                "note": "Curated product-company tech roles",
            },
            {
                "code": "ycombinator",
                "name": "Y Combinator (Work at a Startup)",
                "region": "YC Startups",
                "url": f"https://www.workatastartup.com/jobs?query={q}",
                "note": "YC-backed startups hiring globally & remote",
            },
            {
                "code": "cutshort",
                "name": "Cutshort",
                "region": "India Startups",
                "url": "https://cutshort.io/jobs",
                "note": "Startup tech hiring in India",
            },
            {
                "code": "hirist",
                "name": "Hirist.tech",
                "region": "India Tech",
                "url": f"https://www.hirist.tech/k/{q_slug}-jobs",
                "note": "Software engineering & IT jobs",
            },
            {
                "code": "foundit",
                "name": "Foundit (Monster)",
                "region": "India",
                "url": f"https://www.foundit.in/srp/results?query={q}&locations={loc_q}",
                "note": "Indian IT & corporate roles",
            },
            {
                "code": "glassdoor",
                "name": "Glassdoor India",
                "region": "India & Global",
                "url": f"https://www.glassdoor.co.in/Job/jobs.htm?sc.keyword={q}",
                "note": "Jobs with salary & review insights",
            },
            {
                "code": "freshersworld",
                "name": "Freshersworld",
                "region": "India Freshers",
                "url": f"https://www.freshersworld.com/jobs/jobsearch/{q_slug}-jobs",
                "note": "Off-campus & graduate trainee drives",
            },
            {
                "code": "apna",
                "name": "Apna.co",
                "region": "India",
                "url": "https://apna.co/jobs",
                "note": "Fast-growing Indian jobs marketplace",
            },
        ]
        return Response({"query_used": role_hint, "location_used": loc_hint, "portals": portals})


class ImportJobUrlView(APIView):
    """
    Import any job posting URL from Naukri, LinkedIn, Wellfound, Indeed, Internshala,
    Instahyre, Y Combinator, or a company career page, score it against the candidate
    resume, and make it immediately ready for one-click Apply / live visual handoff.
    """

    def post(self, request):
        import json
        from urllib.parse import urlparse
        import httpx
        from bs4 import BeautifulSoup
        from apps.companies.services import detect_ats_from_url
        from apps.job_sources.connectors import HTTP_HEADERS, _get_or_create_company, save_normalized_job
        from apps.job_sources.models import JobSource
        from apps.matching.services import evaluate_job_match

        url = (request.data.get("url") or "").strip()
        if not url.startswith(("http://", "https://")):
            return Response({"detail": "Please provide a valid http:// or https:// job URL."}, status=status.HTTP_400_BAD_REQUEST)

        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        if not host or host in {"169.254.169.254", "metadata.google.internal", "metadata.internal"}:
            return Response({"detail": "This URL host is not permitted."}, status=status.HTTP_400_BAD_REQUEST)
        title = (request.data.get("title") or "").strip()
        company_name = (request.data.get("company") or "").strip()
        location = (request.data.get("location") or "").strip()
        description = (request.data.get("description") or "").strip()

        portal_code = "company_careers"
        for code in ["naukri", "linkedin", "indeed", "wellfound", "internshala", "instahyre", "cutshort", "hirist", "foundit", "glassdoor", "freshersworld", "apna"]:
            if code in host:
                portal_code = code
                break
        if "workatastartup.com" in host or "ycombinator.com" in host:
            portal_code = "ycombinator"

        # Try fetching public metadata / JSON-LD gracefully (never bypass bot gates)
        ats_platform, _ = detect_ats_from_url(url)
        try:
            with httpx.Client(headers=HTTP_HEADERS, follow_redirects=True, timeout=10.0) as client:
                resp = client.get(url)
                if resp.status_code == 200:
                    soup = BeautifulSoup(resp.text[:150000], "lxml")
                    if ats_platform == "unknown":
                        ats_platform, _ = detect_ats_from_url(str(resp.url), resp.text[:50000])
                    # Schema.org JobPosting JSON-LD
                    for sc in soup.find_all("script", type="application/ld+json"):
                        try:
                            data = json.loads(sc.string or "{}")
                            nodes = data if isinstance(data, list) else [data]
                            for node in nodes:
                                if isinstance(node, dict) and node.get("@type") == "JobPosting":
                                    title = title or str(node.get("title") or "").strip()
                                    description = description or str(node.get("description") or "").strip()
                                    org = node.get("hiringOrganization") or {}
                                    if isinstance(org, dict):
                                        company_name = company_name or str(org.get("name") or "").strip()
                                    job_loc = node.get("jobLocation")
                                    if isinstance(job_loc, dict):
                                        addr = job_loc.get("address") or {}
                                        if isinstance(addr, dict):
                                            location = location or ", ".join(filter(None, [addr.get("addressLocality"), addr.get("addressCountry")]))
                        except Exception:
                            pass
                    if not title:
                        og_title = soup.find("meta", property="og:title")
                        title = (og_title["content"].strip() if og_title and og_title.get("content") else "") or (
                            soup.title.string.strip() if soup.title and soup.title.string else ""
                        )
                    if not description:
                        og_desc = soup.find("meta", property="og:description") or soup.find("meta", attrs={"name": "description"})
                        if og_desc and og_desc.get("content"):
                            description = og_desc["content"].strip()
        except Exception:
            pass

        if not title:
            title = f"Imported Role ({host})"
        if not company_name:
            company_name = host.replace("www.", "").split(".")[0].title()
        if not description:
            description = f"Imported job listing from {url}."

        company = _get_or_create_company(company_name, careers_url=url, ats_platform=ats_platform)
        source_obj = JobSource.objects.filter(code=portal_code).first()
        job, _ = save_normalized_job(
            {
                "source_code": portal_code,
                "external_id": url[:240],
                "title": title[:240],
                "location": location or "India / Remote",
                "description": description,
                "apply_url": url,
                "ats_platform": ats_platform if ats_platform != "unknown" else portal_code,
            },
            company,
            source_obj,
        )
        evaluate_job_match(request.user, job)
        return Response(JobDetailSerializer(job, context={"request": request}).data, status=status.HTTP_201_CREATED)
