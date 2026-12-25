from django.conf import settings
from .models import JobSource

PORTAL_CAPABILITY_DEFINITIONS: list[dict] = [
    # --- Public ATS Connectors ---
    {
        "code": "greenhouse",
        "name": "Greenhouse ATS",
        "category": "public_ats",
        "automation_status": "verified_automated",
        "discovery_supported": True,
        "job_details_supported": True,
        "form_detection_supported": True,
        "form_filling_supported": True,
        "submission_supported": True,
        "auth_required": False,
        "manual_intervention_required": False,
        "known_limitations": (
            "Public Job Board API requires no key. Automated form filling and submission "
            "work on standard Greenhouse boards; pauses for manual entry if an employer enables "
            "email verification codes or anti-bot challenges."
        ),
        "official_docs_url": "https://developers.greenhouse.io/job-board.html",
        "is_enabled": True,
    },
    {
        "code": "lever",
        "name": "Lever ATS",
        "category": "public_ats",
        "automation_status": "verified_automated",
        "discovery_supported": True,
        "job_details_supported": True,
        "form_detection_supported": True,
        "form_filling_supported": True,
        "submission_supported": True,
        "auth_required": False,
        "manual_intervention_required": False,
        "known_limitations": (
            "Public Postings API returns JSON jobs. Form automation supports standard Lever forms "
            "and pauses automatically if hCaptcha/reCAPTCHA is enforced."
        ),
        "official_docs_url": "https://github.com/lever/postings-api",
        "is_enabled": True,
    },
    {
        "code": "ashby",
        "name": "Ashby ATS",
        "category": "public_ats",
        "automation_status": "verified_automated",
        "discovery_supported": True,
        "job_details_supported": True,
        "form_detection_supported": True,
        "form_filling_supported": True,
        "submission_supported": True,
        "auth_required": False,
        "manual_intervention_required": False,
        "known_limitations": (
            "Public posting API supported for discovery. Standard Ashby application forms supported; "
            "pauses if anti-bot verification triggers."
        ),
        "official_docs_url": "https://developers.ashbyhq.com/docs/public-job-posting-api",
        "is_enabled": True,
    },
    {
        "code": "smartrecruiters",
        "name": "SmartRecruiters ATS",
        "category": "public_ats",
        "automation_status": "verified_automated",
        "discovery_supported": True,
        "job_details_supported": True,
        "form_detection_supported": True,
        "form_filling_supported": True,
        "submission_supported": False,
        "auth_required": False,
        "manual_intervention_required": True,
        "known_limitations": (
            "Public Postings API supported for job discovery. Application flows frequently use "
            "multi-step SmartApply widgets or account sign-in; JobPilot fills detected fields and "
            "hands off final review/verification where required."
        ),
        "official_docs_url": "https://developers.smartrecruiters.com/reference/postings-api",
        "is_enabled": True,
    },
    {
        "code": "workable",
        "name": "Workable ATS",
        "category": "public_ats",
        "automation_status": "verified_automated",
        "discovery_supported": True,
        "job_details_supported": True,
        "form_detection_supported": True,
        "form_filling_supported": True,
        "submission_supported": True,
        "auth_required": False,
        "manual_intervention_required": False,
        "known_limitations": (
            "Public widget API supported. Application forms supported via Playwright Workable adapter; "
            "pauses if CAPTCHA is shown."
        ),
        "official_docs_url": "https://workable.readme.io/",
        "is_enabled": True,
    },
    {
        "code": "company_careers",
        "name": "Company Career Websites (JSON-LD / HTML)",
        "category": "company_careers",
        "automation_status": "verified_automated",
        "discovery_supported": True,
        "job_details_supported": True,
        "form_detection_supported": True,
        "form_filling_supported": True,
        "submission_supported": True,
        "auth_required": False,
        "manual_intervention_required": False,
        "known_limitations": (
            "Detects Schema.org JobPosting JSON-LD and ATS redirects on registered career pages. "
            "Standard web forms use the Generic Playwright adapter; proprietary SSO portals hand off cleanly."
        ),
        "official_docs_url": "https://schema.org/JobPosting",
        "is_enabled": True,
    },
    # --- Public No-Key Job APIs & RSS ---
    {
        "code": "remotive",
        "name": "Remotive Public Jobs API",
        "category": "public_api",
        "automation_status": "discovery_plus_ats_apply",
        "discovery_supported": True,
        "job_details_supported": True,
        "form_detection_supported": True,
        "form_filling_supported": True,
        "submission_supported": False,
        "auth_required": False,
        "manual_intervention_required": True,
        "known_limitations": (
            "Public API without key. Listings redirect to employer ATS/career URLs; JobPilot routes "
            "eligible Greenhouse/Lever/Ashby/standard forms automatically and hands off custom portals."
        ),
        "official_docs_url": "https://remotive.com/api-documentation",
        "is_enabled": True,
    },
    {
        "code": "arbeitnow",
        "name": "Arbeitnow Public Job Board API",
        "category": "public_api",
        "automation_status": "discovery_plus_ats_apply",
        "discovery_supported": True,
        "job_details_supported": True,
        "form_detection_supported": True,
        "form_filling_supported": True,
        "submission_supported": False,
        "auth_required": False,
        "manual_intervention_required": True,
        "known_limitations": (
            "Free public JSON job board API. Employer apply URLs are routed to the matching ATS "
            "or Generic Playwright form adapter."
        ),
        "official_docs_url": "https://www.arbeitnow.com/blog/job-board-api",
        "is_enabled": True,
    },
    {
        "code": "themuse",
        "name": "The Muse Public Jobs API",
        "category": "public_api",
        "automation_status": "discovery_plus_ats_apply",
        "discovery_supported": True,
        "job_details_supported": True,
        "form_detection_supported": True,
        "form_filling_supported": True,
        "submission_supported": False,
        "auth_required": False,
        "manual_intervention_required": True,
        "known_limitations": (
            "Public API supporting entry-level/internship filters. Redirects to employer apply page."
        ),
        "official_docs_url": "https://www.themuse.com/developers/api/v2",
        "is_enabled": True,
    },
    {
        "code": "hn_jobs",
        "name": "Hacker News Jobs API",
        "category": "public_api",
        "automation_status": "discovery_plus_ats_apply",
        "discovery_supported": True,
        "job_details_supported": True,
        "form_detection_supported": True,
        "form_filling_supported": True,
        "submission_supported": False,
        "auth_required": False,
        "manual_intervention_required": True,
        "known_limitations": (
            "Official YC Firebase public API for startup engineering roles. Routes to linked ATS/email."
        ),
        "official_docs_url": "https://github.com/HackerNews/API",
        "is_enabled": True,
    },
    {
        "code": "weworkremotely_rss",
        "name": "We Work Remotely RSS Feed",
        "category": "rss_feed",
        "automation_status": "discovery_plus_ats_apply",
        "discovery_supported": True,
        "job_details_supported": True,
        "form_detection_supported": True,
        "form_filling_supported": True,
        "submission_supported": False,
        "auth_required": False,
        "manual_intervention_required": True,
        "known_limitations": "Public RSS feed; employer URL determines automated ATS vs handoff.",
        "official_docs_url": "https://weworkremotely.com/remote-jobs.rss",
        "is_enabled": True,
    },
    # --- Configurable Official APIs ---
    {
        "code": "adzuna",
        "name": "Adzuna Jobs API (India & Global)",
        "category": "configurable_api",
        "automation_status": "requires_credentials",
        "discovery_supported": True,
        "job_details_supported": True,
        "form_detection_supported": False,
        "form_filling_supported": False,
        "submission_supported": False,
        "auth_required": True,
        "manual_intervention_required": True,
        "known_limitations": (
            "Requires free ADZUNA_APP_ID and ADZUNA_APP_KEY in .env. Supports India ('in') search; "
            "redirects to destination board/employer for application."
        ),
        "official_docs_url": "https://developer.adzuna.com/",
        "is_enabled": True,
    },
    {
        "code": "jsearch",
        "name": "JSearch API (Google for Jobs)",
        "category": "configurable_api",
        "automation_status": "requires_credentials",
        "discovery_supported": True,
        "job_details_supported": True,
        "form_detection_supported": False,
        "form_filling_supported": False,
        "submission_supported": False,
        "auth_required": True,
        "manual_intervention_required": True,
        "known_limitations": (
            "Requires RAPIDAPI_JSEARCH_KEY in .env. Aggregates LinkedIn/Indeed/Naukri/company jobs "
            "via authorized Google for Jobs index and links to employer apply options."
        ),
        "official_docs_url": "https://rapidapi.com/letscrape-6bRBa3QguO5/api/jsearch",
        "is_enabled": True,
    },
    {
        "code": "serpapi_jobs",
        "name": "SerpAPI Google Jobs (India & Global)",
        "category": "configurable_api",
        "automation_status": "requires_credentials",
        "discovery_supported": True,
        "job_details_supported": True,
        "form_detection_supported": False,
        "form_filling_supported": False,
        "submission_supported": False,
        "auth_required": True,
        "manual_intervention_required": True,
        "known_limitations": (
            "Requires SERPAPI_KEY in .env (100 free searches/mo). Pulls real listings indexed from "
            "Naukri, LinkedIn, Indeed, Internshala, Wellfound, Instahyre, Glassdoor & company career pages."
        ),
        "official_docs_url": "https://serpapi.com/google-jobs-api",
        "is_enabled": True,
    },
    {
        "code": "jooble",
        "name": "Jooble Jobs API (India)",
        "category": "configurable_api",
        "automation_status": "requires_credentials",
        "discovery_supported": True,
        "job_details_supported": True,
        "form_detection_supported": False,
        "form_filling_supported": False,
        "submission_supported": False,
        "auth_required": True,
        "manual_intervention_required": True,
        "known_limitations": (
            "Requires free JOOBLE_API_KEY in .env. Aggregates jobs from thousands of Indian job boards "
            "and company sites directly into Discover Jobs."
        ),
        "official_docs_url": "https://jooble.org/api/about",
        "is_enabled": True,
    },
    {
        "code": "careerjet",
        "name": "Careerjet Jobs API (India en_IN)",
        "category": "configurable_api",
        "automation_status": "requires_credentials",
        "discovery_supported": True,
        "job_details_supported": True,
        "form_detection_supported": False,
        "form_filling_supported": False,
        "submission_supported": False,
        "auth_required": True,
        "manual_intervention_required": True,
        "known_limitations": (
            "Requires free CAREERJET_API_KEY in .env. Dedicated India locale (en_IN) job search aggregator."
        ),
        "official_docs_url": "https://www.careerjet.com/partners/api/",
        "is_enabled": True,
    },
    # --- Indian & International Job Portals (Honest Capability & Compliance Matrix) ---
    {
        "code": "linkedin",
        "name": "LinkedIn Jobs",
        "category": "portal_assisted",
        "automation_status": "assisted_handoff",
        "discovery_supported": False,
        "job_details_supported": True,
        "form_detection_supported": True,
        "form_filling_supported": True,
        "submission_supported": False,
        "auth_required": True,
        "manual_intervention_required": True,
        "known_limitations": (
            "LinkedIn Job Search/Apply APIs are restricted to approved partners; automated unauthenticated "
            "scraping is prohibited. In an authenticated user browser session, JobPilot detects Easy Apply "
            "fields and fills saved answers, then pauses for candidate confirmation/2FA/anti-bot checks."
        ),
        "official_docs_url": "https://learn.microsoft.com/en-us/linkedin/",
        "is_enabled": True,
    },
    {
        "code": "naukri",
        "name": "Naukri.com",
        "category": "portal_assisted",
        "automation_status": "assisted_handoff",
        "discovery_supported": False,
        "job_details_supported": True,
        "form_detection_supported": True,
        "form_filling_supported": True,
        "submission_supported": False,
        "auth_required": True,
        "manual_intervention_required": True,
        "known_limitations": (
            "No open public API; requires authenticated candidate session and OTP/CAPTCHA compliance. "
            "JobPilot launches user-authenticated Playwright session or prepared handoff with resume & answers."
        ),
        "official_docs_url": "https://www.naukri.com/",
        "is_enabled": True,
    },
    {
        "code": "indeed",
        "name": "Indeed",
        "category": "portal_assisted",
        "automation_status": "assisted_handoff",
        "discovery_supported": False,
        "job_details_supported": True,
        "form_detection_supported": True,
        "form_filling_supported": True,
        "submission_supported": False,
        "auth_required": True,
        "manual_intervention_required": True,
        "known_limitations": (
            "Publisher/Apply APIs are partner-gated and pages enforce Cloudflare/hCaptcha. "
            "JobPilot resolves direct employer ATS links when available or provides prepared user-session handoff."
        ),
        "official_docs_url": "https://developer.indeed.com/",
        "is_enabled": True,
    },
    {
        "code": "internshala",
        "name": "Internshala",
        "category": "portal_assisted",
        "automation_status": "assisted_handoff",
        "discovery_supported": False,
        "job_details_supported": True,
        "form_detection_supported": True,
        "form_filling_supported": True,
        "submission_supported": False,
        "auth_required": True,
        "manual_intervention_required": True,
        "known_limitations": (
            "No public API; requires authenticated session and screening question input. "
            "Provides user-session form assist and prepared answer handoff."
        ),
        "official_docs_url": "https://internshala.com/",
        "is_enabled": True,
    },
    {
        "code": "wellfound",
        "name": "Wellfound (AngelList Talent)",
        "category": "portal_assisted",
        "automation_status": "assisted_handoff",
        "discovery_supported": False,
        "job_details_supported": True,
        "form_detection_supported": True,
        "form_filling_supported": True,
        "submission_supported": False,
        "auth_required": True,
        "manual_intervention_required": True,
        "known_limitations": "Login and anti-bot protected; assisted user-session handoff supported.",
        "official_docs_url": "https://wellfound.com/",
        "is_enabled": True,
    },
    {
        "code": "cutshort",
        "name": "Cutshort",
        "category": "portal_assisted",
        "automation_status": "assisted_handoff",
        "discovery_supported": False,
        "job_details_supported": True,
        "form_detection_supported": True,
        "form_filling_supported": False,
        "submission_supported": False,
        "auth_required": True,
        "manual_intervention_required": True,
        "known_limitations": "Requires OTP login; provides prepared handoff with resume & answers.",
        "official_docs_url": "https://cutshort.io/",
        "is_enabled": True,
    },
    {
        "code": "foundit",
        "name": "Foundit (Monster India)",
        "category": "portal_assisted",
        "automation_status": "assisted_handoff",
        "discovery_supported": False,
        "job_details_supported": True,
        "form_detection_supported": False,
        "form_filling_supported": False,
        "submission_supported": False,
        "auth_required": True,
        "manual_intervention_required": True,
        "known_limitations": "No open public API; login/OTP gated. Prepared manual handoff supported.",
        "official_docs_url": "https://www.foundit.in/",
        "is_enabled": True,
    },
    {
        "code": "glassdoor",
        "name": "Glassdoor",
        "category": "portal_assisted",
        "automation_status": "assisted_handoff",
        "discovery_supported": False,
        "job_details_supported": False,
        "form_detection_supported": False,
        "form_filling_supported": False,
        "submission_supported": False,
        "auth_required": True,
        "manual_intervention_required": True,
        "known_limitations": "Partner-only API and anti-bot protection; prepared manual handoff.",
        "official_docs_url": "https://www.glassdoor.co.in/",
        "is_enabled": True,
    },
    {
        "code": "instahyre",
        "name": "Instahyre",
        "category": "portal_assisted",
        "automation_status": "assisted_handoff",
        "discovery_supported": False,
        "job_details_supported": False,
        "form_detection_supported": False,
        "form_filling_supported": False,
        "submission_supported": False,
        "auth_required": True,
        "manual_intervention_required": True,
        "known_limitations": "Requires authenticated candidate invite account; manual handoff supported.",
        "official_docs_url": "https://www.instahyre.com/",
        "is_enabled": True,
    },
    {
        "code": "timesjobs",
        "name": "TimesJobs",
        "category": "portal_assisted",
        "automation_status": "manual_handoff_only",
        "discovery_supported": False,
        "job_details_supported": False,
        "form_detection_supported": False,
        "form_filling_supported": False,
        "submission_supported": False,
        "auth_required": True,
        "manual_intervention_required": True,
        "known_limitations": "No public API; manual handoff with prepared profile data.",
        "official_docs_url": "https://www.timesjobs.com/",
        "is_enabled": True,
    },
    {
        "code": "shine",
        "name": "Shine.com",
        "category": "portal_assisted",
        "automation_status": "manual_handoff_only",
        "discovery_supported": False,
        "job_details_supported": False,
        "form_detection_supported": False,
        "form_filling_supported": False,
        "submission_supported": False,
        "auth_required": True,
        "manual_intervention_required": True,
        "known_limitations": "No public API; OTP/login gated. Prepared manual handoff.",
        "official_docs_url": "https://www.shine.com/",
        "is_enabled": True,
    },
    {
        "code": "hirist",
        "name": "Hirist.tech",
        "category": "portal_assisted",
        "automation_status": "assisted_handoff",
        "discovery_supported": False,
        "job_details_supported": False,
        "form_detection_supported": False,
        "form_filling_supported": False,
        "submission_supported": False,
        "auth_required": True,
        "manual_intervention_required": True,
        "known_limitations": "No open public API; login/OTP gated. Prepared manual handoff.",
        "official_docs_url": "https://www.hirist.tech/",
        "is_enabled": True,
    },
    {
        "code": "freshersworld",
        "name": "Freshersworld",
        "category": "portal_assisted",
        "automation_status": "manual_handoff_only",
        "discovery_supported": False,
        "job_details_supported": False,
        "form_detection_supported": False,
        "form_filling_supported": False,
        "submission_supported": False,
        "auth_required": True,
        "manual_intervention_required": True,
        "known_limitations": "No public API; manual handoff with prepared resume & answers.",
        "official_docs_url": "https://www.freshersworld.com/",
        "is_enabled": True,
    },
    {
        "code": "apna",
        "name": "Apna.co",
        "category": "portal_assisted",
        "automation_status": "manual_handoff_only",
        "discovery_supported": False,
        "job_details_supported": False,
        "form_detection_supported": False,
        "form_filling_supported": False,
        "submission_supported": False,
        "auth_required": True,
        "manual_intervention_required": True,
        "known_limitations": "Mobile/OTP-gated application workflow; manual handoff supported.",
        "official_docs_url": "https://apna.co/",
        "is_enabled": True,
    },
    # --- Additional Free Public APIs & Y Combinator ---
    {
        "code": "hn_who_is_hiring",
        "name": "Y Combinator / HN Who is Hiring (Algolia API)",
        "category": "public_api",
        "automation_status": "discovery_plus_ats_apply",
        "discovery_supported": True,
        "job_details_supported": True,
        "form_detection_supported": True,
        "form_filling_supported": True,
        "submission_supported": False,
        "auth_required": False,
        "manual_intervention_required": True,
        "known_limitations": (
            "Official public Algolia HN API scanning the latest 'Ask HN: Who is hiring?' thread. "
            "Routes directly to linked company Greenhouse/Lever/Ashby/career forms automatically."
        ),
        "official_docs_url": "https://hn.algolia.com/api",
        "is_enabled": True,
    },
    {
        "code": "jobicy",
        "name": "Jobicy Public Remote Jobs API",
        "category": "public_api",
        "automation_status": "discovery_plus_ats_apply",
        "discovery_supported": True,
        "job_details_supported": True,
        "form_detection_supported": True,
        "form_filling_supported": True,
        "submission_supported": False,
        "auth_required": False,
        "manual_intervention_required": True,
        "known_limitations": "Free public JSON API (no key required). Links route to employer ATS/form.",
        "official_docs_url": "https://jobicy.com/jobs-rss-feed",
        "is_enabled": True,
    },
    {
        "code": "himalayas",
        "name": "Himalayas Public Jobs API",
        "category": "public_api",
        "automation_status": "discovery_plus_ats_apply",
        "discovery_supported": True,
        "job_details_supported": True,
        "form_detection_supported": True,
        "form_filling_supported": True,
        "submission_supported": False,
        "auth_required": False,
        "manual_intervention_required": True,
        "known_limitations": "Free public JSON API (no key required). Employer URLs route to matching ATS.",
        "official_docs_url": "https://himalayas.app/api",
        "is_enabled": True,
    },
    {
        "code": "remoteok",
        "name": "RemoteOK Public API",
        "category": "public_api",
        "automation_status": "discovery_plus_ats_apply",
        "discovery_supported": True,
        "job_details_supported": True,
        "form_detection_supported": True,
        "form_filling_supported": True,
        "submission_supported": False,
        "auth_required": False,
        "manual_intervention_required": True,
        "known_limitations": "Free public JSON API (no key required). Direct apply links route to employer ATS.",
        "official_docs_url": "https://remoteok.com/api",
        "is_enabled": True,
    },
    {
        "code": "ycombinator",
        "name": "Y Combinator (Work at a Startup)",
        "category": "portal_assisted",
        "automation_status": "assisted_handoff",
        "discovery_supported": False,
        "job_details_supported": True,
        "form_detection_supported": True,
        "form_filling_supported": True,
        "submission_supported": False,
        "auth_required": True,
        "manual_intervention_required": True,
        "known_limitations": (
            "Work at a Startup requires YC account sign-in; use 'HN Who is Hiring' for public YC startup "
            "discovery or Import URL to launch assisted application handoff."
        ),
        "official_docs_url": "https://www.workatastartup.com/",
        "is_enabled": True,
    },
]


def ensure_job_sources():
    existing_map = {s.code: s for s in JobSource.objects.all()}
    for item in PORTAL_CAPABILITY_DEFINITIONS:
        defaults = dict(item)
        code = defaults.pop("code")
        if code == "adzuna" and settings.ADZUNA_APP_ID and settings.ADZUNA_APP_KEY:
            defaults["automation_status"] = "discovery_plus_ats_apply"
        elif code == "jsearch" and settings.RAPIDAPI_JSEARCH_KEY:
            defaults["automation_status"] = "discovery_plus_ats_apply"
        elif code == "serpapi_jobs" and settings.SERPAPI_KEY:
            defaults["automation_status"] = "discovery_plus_ats_apply"
        elif code == "jooble" and getattr(settings, "JOOBLE_API_KEY", ""):
            defaults["automation_status"] = "discovery_plus_ats_apply"
        elif code == "careerjet" and getattr(settings, "CAREERJET_API_KEY", ""):
            defaults["automation_status"] = "discovery_plus_ats_apply"

        obj = existing_map.get(code)
        if obj is None:
            JobSource.objects.create(code=code, **defaults)
        else:
            changed = any(getattr(obj, k) != v for k, v in defaults.items() if k != "is_enabled")
            if changed:
                for k, v in defaults.items():
                    if k != "is_enabled":
                        setattr(obj, k, v)
                obj.save()
