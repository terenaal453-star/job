import re
from urllib.parse import urlparse
from django.utils.text import slugify
import httpx
from .models import Company

# Curated starter registry of real companies using public ATS feeds
# (including global tech, startups, product companies, and India-hiring employers).
SEED_COMPANIES = [
    {
        "name": "Postman",
        "website": "https://www.postman.com",
        "careers_url": "https://www.postman.com/company/careers/",
        "ats_platform": "greenhouse",
        "ats_board_token": "postman",
        "industry": "Developer Tools / SaaS",
        "company_type": "product",
        "locations": ["Bengaluru", "San Francisco", "Remote"],
        "hires_freshers": True,
    },
    {
        "name": "Razorpay",
        "website": "https://razorpay.com",
        "careers_url": "https://razorpay.com/jobs/",
        "ats_platform": "greenhouse",
        "ats_board_token": "razorpaysoftwareprivatelimited",
        "industry": "Fintech",
        "company_type": "product",
        "locations": ["Bengaluru", "Mumbai", "Remote"],
        "hires_freshers": True,
    },
    {
        "name": "Cloudflare",
        "website": "https://www.cloudflare.com",
        "careers_url": "https://www.cloudflare.com/careers/",
        "ats_platform": "greenhouse",
        "ats_board_token": "cloudflare",
        "industry": "Cloud / Security",
        "company_type": "enterprise",
        "locations": ["Bengaluru", "Hyderabad", "Pune", "Remote"],
        "hires_freshers": True,
    },
    {
        "name": "GitLab",
        "website": "https://about.gitlab.com",
        "careers_url": "https://about.gitlab.com/jobs/",
        "ats_platform": "greenhouse",
        "ats_board_token": "gitlab",
        "industry": "DevOps / Developer Platform",
        "company_type": "product",
        "locations": ["Remote", "India"],
        "hires_freshers": True,
    },
    {
        "name": "Databricks",
        "website": "https://www.databricks.com",
        "careers_url": "https://www.databricks.com/company/careers",
        "ats_platform": "greenhouse",
        "ats_board_token": "databricks",
        "industry": "Data & AI",
        "company_type": "enterprise",
        "locations": ["Bengaluru", "Mumbai", "Remote"],
        "hires_freshers": True,
    },
    {
        "name": "Grafana Labs",
        "website": "https://grafana.com",
        "careers_url": "https://grafana.com/about/careers/",
        "ats_platform": "greenhouse",
        "ats_board_token": "grafanalabs",
        "industry": "Observability / Cloud",
        "company_type": "product",
        "locations": ["Remote", "India"],
        "hires_freshers": True,
    },
    {
        "name": "Stripe",
        "website": "https://stripe.com",
        "careers_url": "https://stripe.com/jobs",
        "ats_platform": "greenhouse",
        "ats_board_token": "stripe",
        "industry": "Fintech / Payments",
        "company_type": "product",
        "locations": ["Bengaluru", "Remote"],
        "hires_freshers": True,
    },
    {
        "name": "Zepto",
        "website": "https://www.zeptonow.com",
        "careers_url": "https://jobs.lever.co/zepto",
        "ats_platform": "lever",
        "ats_board_token": "zepto",
        "industry": "Quick Commerce",
        "company_type": "startup",
        "locations": ["Mumbai", "Bengaluru", "Hyderabad"],
        "hires_freshers": True,
    },
    {
        "name": "CRED",
        "website": "https://cred.club",
        "careers_url": "https://jobs.lever.co/cred",
        "ats_platform": "lever",
        "ats_board_token": "cred",
        "industry": "Fintech",
        "company_type": "product",
        "locations": ["Bengaluru"],
        "hires_freshers": True,
    },
    {
        "name": "Linear",
        "website": "https://linear.app",
        "careers_url": "https://jobs.ashbyhq.com/linear",
        "ats_platform": "ashby",
        "ats_board_token": "linear",
        "industry": "Productivity SaaS",
        "company_type": "startup",
        "locations": ["Remote"],
        "hires_freshers": False,
    },
    {
        "name": "Supabase",
        "website": "https://supabase.com",
        "careers_url": "https://jobs.ashbyhq.com/supabase",
        "ats_platform": "ashby",
        "ats_board_token": "supabase",
        "industry": "Developer Platform / Database",
        "company_type": "startup",
        "locations": ["Remote"],
        "hires_freshers": True,
    },
    {
        "name": "Visa",
        "website": "https://www.visa.co.in",
        "careers_url": "https://jobs.smartrecruiters.com/Visa",
        "ats_platform": "smartrecruiters",
        "ats_board_token": "Visa",
        "industry": "Fintech / Payments",
        "company_type": "enterprise",
        "locations": ["Bengaluru", "Mumbai", "Pune"],
        "hires_freshers": True,
    },
    {
        "name": "Bosch",
        "website": "https://www.bosch.in",
        "careers_url": "https://jobs.smartrecruiters.com/BoschGroup",
        "ats_platform": "smartrecruiters",
        "ats_board_token": "BoschGroup",
        "industry": "Engineering / Technology",
        "company_type": "enterprise",
        "locations": ["Bengaluru", "Pune", "Chennai", "Hyderabad"],
        "hires_freshers": True,
    },
    # --- Expanded India-Hiring & Global Tech / Startup ATS Boards ---
    {
        "name": "PhonePe",
        "website": "https://www.phonepe.com",
        "careers_url": "https://boards.greenhouse.io/phonepe",
        "ats_platform": "greenhouse",
        "ats_board_token": "phonepe",
        "industry": "Fintech / Payments",
        "company_type": "product",
        "locations": ["Bengaluru", "Pune", "Mumbai"],
        "hires_freshers": True,
    },
    {
        "name": "Groww",
        "website": "https://groww.in",
        "careers_url": "https://job-boards.greenhouse.io/groww",
        "ats_platform": "greenhouse",
        "ats_board_token": "groww",
        "industry": "Fintech / Investing",
        "company_type": "product",
        "locations": ["Bengaluru"],
        "hires_freshers": True,
    },
    {
        "name": "Meesho",
        "website": "https://www.meesho.io",
        "careers_url": "https://jobs.lever.co/meesho",
        "ats_platform": "lever",
        "ats_board_token": "meesho",
        "industry": "E-commerce",
        "company_type": "product",
        "locations": ["Bengaluru"],
        "hires_freshers": True,
    },
    {
        "name": "BrowserStack",
        "website": "https://www.browserstack.com",
        "careers_url": "https://boards.greenhouse.io/browserstack",
        "ats_platform": "greenhouse",
        "ats_board_token": "browserstack",
        "industry": "Developer Tools / Testing",
        "company_type": "product",
        "locations": ["Mumbai", "Remote"],
        "hires_freshers": True,
    },
    {
        "name": "Chargebee",
        "website": "https://www.chargebee.com",
        "careers_url": "https://jobs.lever.co/chargebee",
        "ats_platform": "lever",
        "ats_board_token": "chargebee",
        "industry": "SaaS / Billing",
        "company_type": "product",
        "locations": ["Chennai", "Bengaluru", "Remote"],
        "hires_freshers": True,
    },
    {
        "name": "CleverTap",
        "website": "https://clevertap.com",
        "careers_url": "https://jobs.lever.co/clevertap",
        "ats_platform": "lever",
        "ats_board_token": "clevertap",
        "industry": "SaaS / Analytics",
        "company_type": "product",
        "locations": ["Mumbai", "Bengaluru", "Pune"],
        "hires_freshers": True,
    },
    {
        "name": "Hasura",
        "website": "https://hasura.io",
        "careers_url": "https://boards.greenhouse.io/hasura",
        "ats_platform": "greenhouse",
        "ats_board_token": "hasura",
        "industry": "Developer Tools / GraphQL",
        "company_type": "startup",
        "locations": ["Bengaluru", "Remote"],
        "hires_freshers": True,
    },
    {
        "name": "Freshworks",
        "website": "https://www.freshworks.com",
        "careers_url": "https://jobs.smartrecruiters.com/Freshworks",
        "ats_platform": "smartrecruiters",
        "ats_board_token": "Freshworks",
        "industry": "SaaS / Enterprise",
        "company_type": "product",
        "locations": ["Chennai", "Bengaluru", "Hyderabad"],
        "hires_freshers": True,
    },
    {
        "name": "MongoDB",
        "website": "https://www.mongodb.com",
        "careers_url": "https://boards.greenhouse.io/mongodb",
        "ats_platform": "greenhouse",
        "ats_board_token": "mongodb",
        "industry": "Database / Cloud",
        "company_type": "enterprise",
        "locations": ["Bengaluru", "Gurugram", "Remote"],
        "hires_freshers": True,
    },
    {
        "name": "Elastic",
        "website": "https://www.elastic.co",
        "careers_url": "https://boards.greenhouse.io/elastic",
        "ats_platform": "greenhouse",
        "ats_board_token": "elastic",
        "industry": "Search / Observability",
        "company_type": "product",
        "locations": ["Bengaluru", "Remote"],
        "hires_freshers": True,
    },
    {
        "name": "Twilio",
        "website": "https://www.twilio.com",
        "careers_url": "https://boards.greenhouse.io/twilio",
        "ats_platform": "greenhouse",
        "ats_board_token": "twilio",
        "industry": "Cloud Communications",
        "company_type": "enterprise",
        "locations": ["Bengaluru", "Remote"],
        "hires_freshers": True,
    },
    {
        "name": "Confluent",
        "website": "https://www.confluent.io",
        "careers_url": "https://jobs.ashbyhq.com/confluent",
        "ats_platform": "ashby",
        "ats_board_token": "confluent",
        "industry": "Data Streaming / Cloud",
        "company_type": "enterprise",
        "locations": ["Bengaluru", "Remote"],
        "hires_freshers": True,
    },
    {
        "name": "Vercel",
        "website": "https://vercel.com",
        "careers_url": "https://boards.greenhouse.io/vercel",
        "ats_platform": "greenhouse",
        "ats_board_token": "vercel",
        "industry": "Cloud / Frontend Platform",
        "company_type": "startup",
        "locations": ["Remote"],
        "hires_freshers": True,
    },
    {
        "name": "PostHog",
        "website": "https://posthog.com",
        "careers_url": "https://jobs.ashbyhq.com/posthog",
        "ats_platform": "ashby",
        "ats_board_token": "posthog",
        "industry": "Product Analytics / Open Source",
        "company_type": "startup",
        "locations": ["Remote"],
        "hires_freshers": True,
    },
    {
        "name": "Sentry",
        "website": "https://sentry.io",
        "careers_url": "https://jobs.ashbyhq.com/sentry",
        "ats_platform": "ashby",
        "ats_board_token": "sentry",
        "industry": "Developer Tools / Observability",
        "company_type": "product",
        "locations": ["Remote"],
        "hires_freshers": True,
    },
    {
        "name": "Render",
        "website": "https://render.com",
        "careers_url": "https://jobs.ashbyhq.com/render",
        "ats_platform": "ashby",
        "ats_board_token": "render",
        "industry": "Cloud Infrastructure",
        "company_type": "startup",
        "locations": ["Remote"],
        "hires_freshers": True,
    },
    {
        "name": "HashiCorp",
        "website": "https://www.hashicorp.com",
        "careers_url": "https://boards.greenhouse.io/hashicorp",
        "ats_platform": "greenhouse",
        "ats_board_token": "hashicorp",
        "industry": "DevOps / Infrastructure",
        "company_type": "enterprise",
        "locations": ["Bengaluru", "Remote"],
        "hires_freshers": True,
    },
    {
        "name": "Airbnb",
        "website": "https://www.airbnb.com",
        "careers_url": "https://boards.greenhouse.io/airbnb",
        "ats_platform": "greenhouse",
        "ats_board_token": "airbnb",
        "industry": "Consumer Tech",
        "company_type": "enterprise",
        "locations": ["Bengaluru", "Gurugram", "Remote"],
        "hires_freshers": True,
    },
    {
        "name": "Coinbase",
        "website": "https://www.coinbase.com",
        "careers_url": "https://boards.greenhouse.io/coinbase",
        "ats_platform": "greenhouse",
        "ats_board_token": "coinbase",
        "industry": "Fintech / Crypto",
        "company_type": "enterprise",
        "locations": ["Bengaluru", "Hyderabad", "Remote"],
        "hires_freshers": True,
    },
    {
        "name": "Dropbox",
        "website": "https://www.dropbox.com",
        "careers_url": "https://boards.greenhouse.io/dropbox",
        "ats_platform": "greenhouse",
        "ats_board_token": "dropbox",
        "industry": "Cloud Storage / Productivity",
        "company_type": "enterprise",
        "locations": ["Remote"],
        "hires_freshers": True,
    },
    {
        "name": "Figma",
        "website": "https://www.figma.com",
        "careers_url": "https://boards.greenhouse.io/figma",
        "ats_platform": "greenhouse",
        "ats_board_token": "figma",
        "industry": "Design / SaaS",
        "company_type": "product",
        "locations": ["Bengaluru", "Remote"],
        "hires_freshers": True,
    },
    {
        "name": "Reddit",
        "website": "https://www.redditinc.com",
        "careers_url": "https://boards.greenhouse.io/reddit",
        "ats_platform": "greenhouse",
        "ats_board_token": "reddit",
        "industry": "Social / Platform",
        "company_type": "enterprise",
        "locations": ["Remote"],
        "hires_freshers": True,
    },
    {
        "name": "Discord",
        "website": "https://discord.com",
        "careers_url": "https://boards.greenhouse.io/discord",
        "ats_platform": "greenhouse",
        "ats_board_token": "discord",
        "industry": "Communications / Platform",
        "company_type": "product",
        "locations": ["Remote"],
        "hires_freshers": True,
    },
    {
        "name": "Scale AI",
        "website": "https://scale.com",
        "careers_url": "https://boards.greenhouse.io/scaleai",
        "ats_platform": "greenhouse",
        "ats_board_token": "scaleai",
        "industry": "AI / Data",
        "company_type": "product",
        "locations": ["Remote"],
        "hires_freshers": True,
    },
    {
        "name": "Anthropic",
        "website": "https://www.anthropic.com",
        "careers_url": "https://boards.greenhouse.io/anthropic",
        "ats_platform": "greenhouse",
        "ats_board_token": "anthropic",
        "industry": "AI Research / Platform",
        "company_type": "product",
        "locations": ["Remote"],
        "hires_freshers": True,
    },
    {
        "name": "OpenAI",
        "website": "https://openai.com",
        "careers_url": "https://jobs.ashbyhq.com/openai",
        "ats_platform": "ashby",
        "ats_board_token": "openai",
        "industry": "AI Research / Platform",
        "company_type": "product",
        "locations": ["Remote"],
        "hires_freshers": True,
    },
]


def detect_ats_from_url(url: str, html: str = "") -> tuple[str, str]:
    """Detect ATS platform and board token from a career URL or HTML snippet."""
    combined = f"{url}\n{html}"

    gh = re.search(r"(?:job-boards|boards)\.greenhouse\.io/(?:embed/job_board\?for=)?([A-Za-z0-9_-]+)", combined, re.I)
    if gh:
        return "greenhouse", gh.group(1)

    lv = re.search(r"jobs\.lever\.co/([A-Za-z0-9_-]+)", combined, re.I)
    if lv:
        return "lever", lv.group(1)

    ab = re.search(r"jobs\.ashbyhq\.com/([A-Za-z0-9_.-]+)", combined, re.I)
    if ab:
        return "ashby", ab.group(1)

    sr = re.search(r"jobs\.smartrecruiters\.com/([A-Za-z0-9_.-]+)", combined, re.I)
    if sr:
        return "smartrecruiters", sr.group(1)

    wk = re.search(r"apply\.workable\.com/([A-Za-z0-9_-]+)", combined, re.I)
    if wk:
        return "workable", wk.group(1)

    if "JobPosting" in html:
        return "custom_jsonld", url

    return "unknown", ""


def probe_company_careers(careers_url: str, timeout: float = 8.0) -> tuple[str, str]:
    """Inspect a manually entered careers URL to auto-detect its ATS platform."""
    ats, token = detect_ats_from_url(careers_url)
    if ats != "unknown":
        return ats, token
    try:
        resp = httpx.get(careers_url, timeout=timeout, follow_redirects=True, headers={"User-Agent": "JobPilotBot/1.0"})
        if resp.status_code == 200:
            ats, token = detect_ats_from_url(str(resp.url), resp.text[:100000])
            return ats, token
    except Exception:
        pass
    return "custom_jsonld", careers_url


def ensure_seed_companies():
    for entry in SEED_COMPANIES:
        slug = slugify(entry["name"])
        Company.objects.get_or_create(
            slug=slug,
            defaults={
                "name": entry["name"],
                "website": entry["website"],
                "careers_url": entry["careers_url"],
                "ats_platform": entry["ats_platform"],
                "ats_board_token": entry["ats_board_token"],
                "industry": entry["industry"],
                "company_type": entry["company_type"],
                "locations": entry["locations"],
                "hires_freshers": entry["hires_freshers"],
                "application_method": "ats_api_and_form",
            },
        )
