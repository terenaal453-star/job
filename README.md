# JobPilot — AI-Powered Job Discovery & One-Click Application Agent

JobPilot is a full-stack personal job discovery and application agent built around a single workflow:

**Upload Resume → Extract Verified Candidate Profile → Discover Jobs Across Public ATS & APIs → Intelligent Match & Eligibility Scoring → Click Apply → Auto-Fill & Upload Resume → Ask Only for Missing Info → Remember Verified Answers → Submit & Verify → Update Application Tracker & 5-Sheet Excel Workbook**

---

## Architecture

- **Frontend**: Next.js 15, TypeScript, Tailwind CSS (`frontend/`) — Linear/Notion-inspired responsive UI with light/dark mode and 11 navigation sections.
- **Backend**: Python 3.11, Django 5.1, Django REST Framework (`backend/`) — 15 modular Django apps (`accounts`, `candidates`, `resumes`, `skills`, `companies`, `job_sources`, `jobs`, `matching`, `ai_services`, `candidate_memory`, `applications`, `browser_automation`, `notifications`, `analytics`, `audit`).
- **Database**: PostgreSQL + `pgvector` in Docker/production (`DATABASE_URL`), with automatic SQLite fallback for local development.
- **Background Processing**: Celery + Redis + `django-celery-beat` in Docker/production, with a lightweight daemon thread / eager fallback locally when Redis is not configured.
- **Browser Automation**: Playwright Chromium with isolated browser contexts, user-controlled `storage_state` session references (no plaintext passwords), multi-step form detection, resume upload, CAPTCHA/OTP/login pause & manual handoff, and DOM/URL submission verification.
- **AI Layer**: Provider-independent (`local` deterministic NLP + 384-d semantic concept embeddings by default — zero paid API required; optional `ollama` local LLM; optional `openai`-compatible API with strict PII privacy guard).
- **Excel Tracking**: Automatically maintained 5-sheet workbook via `openpyxl` (`Applications`, `Dashboard`, `Activity Log`, `Failed Applications`, `Interview Tracker`).

---

## Quick Start (Docker Compose — Full Stack with PostgreSQL + pgvector + Redis + Celery)

```bash
cp .env.example .env
# Edit DJANGO_SECRET_KEY in .env
docker compose up -d --build
```

Optional local Ollama LLM:

```bash
docker compose --profile ollama up -d
```

- Frontend: `http://localhost:3000`
- Backend API: `http://localhost:8000/api/v1/health/`
- Stop: `docker compose down`

---

## Quick Start (Native Linux / macOS)

```bash
chmod +x scripts/*.sh
./scripts/setup.sh
./scripts/start.sh
```

## Quick Start (Windows PowerShell)

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
.\scripts\setup.ps1
```

Then start backend & frontend in two terminals:

```powershell
cd backend; .\.venv\Scripts\python.exe manage.py runserver 0.0.0.0:8000
cd frontend; npm run dev
```

---

## Portal & ATS Capability Registry (Honest Disclosure)

| Source / Portal | Discovery | Form Detection / Fill | Auto Submit | Auth Required | Notes |
| --- | --- | --- | --- | --- | --- |
| Greenhouse ATS | Public API | Yes | Yes* | No | *Pauses if email code or CAPTCHA shown |
| Lever ATS | Public API | Yes | Yes* | No | *Pauses on hCaptcha/reCAPTCHA |
| Ashby ATS | Public API | Yes | Yes* | No | *Pauses on bot challenge |
| Workable ATS | Public API | Yes | Yes* | No | *Pauses on CAPTCHA |
| SmartRecruiters | Public API | Yes | Handoff | No | SmartApply/account walls handed off cleanly |
| Company Careers (JSON-LD) | Yes | Yes | Yes* | No | Generic Playwright adapter; SSO handed off |
| Remotive / Arbeitnow / The Muse / WWR RSS | Public API/RSS | Routed to ATS | Routed | No | No API key required |
| Adzuna / JSearch / SerpAPI | Requires Key | Redirect | Handoff | API Key | Configure keys in `.env` |
| LinkedIn / Naukri / Indeed / Internshala / Wellfound | Restricted | Assisted Session | Handoff | Yes | Login/OTP/anti-bot respected; never bypassed |
| Cutshort / Foundit / Glassdoor / Instahyre / TimesJobs / Shine / Hirist / Freshersworld / Apna | Restricted | Manual Handoff | Handoff | Yes | Prepared resume + copy-ready verified answers |

JobPilot never bypasses CAPTCHAs, OTPs, 2FA, login walls, rate limits, or Terms of Service, and never stores portal passwords in plaintext.

---

## Running Tests

```bash
cd backend
.venv/bin/pytest
```

The test suite includes PDF/DOCX/TXT resume parsing, verified-field preservation on replacement upload, ATS connectors & deduplication, prompt-injection sanitization, weighted matching with strict eligibility caps, semantic candidate memory & secret blocking, security/isolation checks, Excel 5-sheet verification, AND a full Playwright Chromium E2E test against the built-in local Mock ATS (`/mock-ats/...`).

---

## Troubleshooting

Run diagnostics on Linux/macOS:

```bash
./scripts/troubleshoot.sh
```
