"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  Bookmark,
  ChevronDown,
  ChevronUp,
  ExternalLink,
  Eye,
  EyeOff,
  Globe,
  Link2,
  Loader2,
  MapPin,
  RefreshCw,
  Search,
  Send,
  Sparkles,
  Star,
  Zap,
} from "lucide-react";
import { apiRequest, type PaginatedResponse } from "@/lib/api";
import type { Job } from "@/lib/types";
import { StatusBadge } from "./StatusBadge";

interface JobsViewProps {
  recommendedOnly?: boolean;
  onApply: (job: Job, mode?: "apply" | "preview" | "submit") => void;
  refreshSignal?: number;
}

export function JobsView({ recommendedOnly = false, onApply, refreshSignal = 0 }: JobsViewProps) {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [totalCount, setTotalCount] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [discovering, setDiscovering] = useState(false);
  const [message, setMessage] = useState("");
  const [expandedId, setExpandedId] = useState<string | null>(null);

  // Filters
  const [q, setQ] = useState("");
  const [workMode, setWorkMode] = useState("");
  const [empType, setEmpType] = useState("");
  const [expLevel, setExpLevel] = useState("");
  const [locationFilter, setLocationFilter] = useState("");
  const [sourceFilter, setSourceFilter] = useState("");
  const [sort, setSort] = useState("-match");
  const [importUrl, setImportUrl] = useState("");
  const [importing, setImporting] = useState(false);
  const [aggregators, setAggregators] = useState<Array<{ code: string; name: string; automation_status: string; official_docs_url: string }>>([]);
  const [selPortals, setSelPortals] = useState<Array<{ id?: string; code: string; name: string; default_url: string; has_profile: boolean; requires_login?: boolean; is_custom?: boolean }>>([]);
  const [resumeQueryInfo, setResumeQueryInfo] = useState<{ query: string; location: string }>({ query: "", location: "" });
  const [selBusyCode, setSelBusyCode] = useState("");
  const [selCustomUrl, setSelCustomUrl] = useState("");
  const [newPortalName, setNewPortalName] = useState("");
  const [newPortalUrl, setNewPortalUrl] = useState("");
  const [newPortalLogin, setNewPortalLogin] = useState(true);
  const [addingPortal, setAddingPortal] = useState(false);

  const loadSeleniumStatus = useCallback(async () => {
    try {
      const st = await apiRequest<{
        resume_query?: string;
        resume_location?: string;
        portals: Array<{ id?: string; code: string; name: string; default_url: string; has_profile: boolean; requires_login?: boolean; is_custom?: boolean }>;
      }>("/browser/selenium/status/");
      setSelPortals(st.portals || []);
      if (st.resume_query) {
        setResumeQueryInfo({ query: st.resume_query, location: st.resume_location || "" });
      }
    } catch {
      // ignore
    }
  }, []);

  async function handleAddCustomPortal(e: React.FormEvent) {
    e.preventDefault();
    if (!newPortalName.trim() || !newPortalUrl.trim()) return;
    setAddingPortal(true);
    setMessage("");
    try {
      const saved = await apiRequest<{ name: string; code: string }>("/sources/custom-portal/", {
        method: "POST",
        body: JSON.stringify({
          name: newPortalName.trim(),
          url: newPortalUrl.trim(),
          requires_login: newPortalLogin,
        }),
      });
      setMessage(`Saved "${saved.name}" permanently. Click Login (if needed) and Scan anytime to pull jobs from it.`);
      setNewPortalName("");
      setNewPortalUrl("");
      await loadSeleniumStatus();
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Could not save custom portal.");
    } finally {
      setAddingPortal(false);
    }
  }

  async function handleDeleteCustomPortal(id: string, name: string) {
    try {
      await apiRequest(`/sources/custom-portal/${id}/`, { method: "DELETE" });
      setMessage(`Removed custom portal "${name}".`);
      await loadSeleniumStatus();
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Could not remove portal.");
    }
  }

  useEffect(() => {
    apiRequest<PaginatedResponse<{ code: string; name: string; category: string; automation_status: string; official_docs_url: string }>>("/sources/?page_size=100")
      .then((res) => {
        const list = (res.results || []).filter((s) => s.category === "configurable_api");
        setAggregators(list);
      })
      .catch(() => {});
    loadSeleniumStatus();
  }, [loadSeleniumStatus]);

  async function handleSelLogin(portal: { code: string; name: string; default_url: string }) {
    setSelBusyCode(`login:${portal.code}`);
    setMessage("");
    try {
      const res = await apiRequest<{ message: string }>("/browser/selenium/open-login/", {
        method: "POST",
        body: JSON.stringify({ portal_code: portal.code, url: portal.default_url }),
      });
      setMessage(`${portal.name}: ${res.message}`);
      await loadSeleniumStatus();
    } catch (err) {
      setMessage(err instanceof Error ? err.message : `Could not open login browser for ${portal.name}.`);
    } finally {
      setSelBusyCode("");
    }
  }

  async function handleSelScan(code: string, name: string, url: string) {
    if (!url.trim()) return;
    setSelBusyCode(`scan:${code}`);
    setMessage("");
    try {
      const res = await apiRequest<{ new_jobs: number; found: number; blocked: boolean; message: string }>(
        "/browser/selenium/scan-url/",
        {
          method: "POST",
          body: JSON.stringify({ portal_code: code, url: url.trim() }),
        }
      );
      setMessage(`${name} (Selenium): ${res.message}`);
      if (!res.blocked && res.found > 0) {
        setPage(1);
        await loadJobs();
      }
      await loadSeleniumStatus();
    } catch (err) {
      setMessage(err instanceof Error ? err.message : `Selenium scan failed for ${name}.`);
    } finally {
      setSelBusyCode("");
    }
  }

  async function handleImportUrl(e: React.FormEvent) {
    e.preventDefault();
    if (!importUrl.trim()) return;
    setImporting(true);
    setMessage("");
    try {
      const created = await apiRequest<Job>("/jobs/import-url/", {
        method: "POST",
        body: JSON.stringify({ url: importUrl.trim() }),
      });
      setImportUrl("");
      setMessage(`Imported "${created.title}" from ${created.company_name}. Opening match list — click Apply to launch the live browser window.`);
      await loadJobs();
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Could not import job URL.");
    } finally {
      setImporting(false);
    }
  }

  const loadJobs = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams();
      params.set("page", String(page));
      params.set("sort", sort);
      if (recommendedOnly) params.set("recommended", "true");
      if (q.trim()) params.set("q", q.trim());
      if (workMode) params.set("work_mode", workMode);
      if (empType) params.set("employment_type", empType);
      if (expLevel) params.set("experience_level", expLevel);
      if (locationFilter.trim()) params.set("city", locationFilter.trim());
      if (sourceFilter) params.set("source_code", sourceFilter);

      const res = await apiRequest<PaginatedResponse<Job>>(`/jobs/?${params.toString()}`);
      setJobs(res.results || []);
      setTotalCount(res.count || 0);
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Failed to load jobs.");
    } finally {
      setLoading(false);
    }
  }, [page, sort, recommendedOnly, q, workMode, empType, expLevel, locationFilter, sourceFilter]);

  useEffect(() => {
    loadJobs();
  }, [loadJobs, refreshSignal]);

  async function handleDiscoverNow() {
    setDiscovering(true);
    setMessage("");
    try {
      const res = await apiRequest<{ new_jobs: number; companies_checked: number; matched_jobs_updated: number }>(
        "/sources/discover/",
        { method: "POST" }
      );
      setMessage(
        `Scanned ${res.companies_checked} company ATS boards & public feeds. Found ${res.new_jobs} new jobs and updated ${res.matched_jobs_updated} match scores.`
      );
      setPage(1);
      await loadJobs();
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Discovery run failed.");
    } finally {
      setDiscovering(false);
    }
  }

  async function updateSavedState(job: Job, state: "saved" | "shortlisted" | "ignored" | "clear") {
    try {
      await apiRequest(`/jobs/${job.id}/state/`, {
        method: "POST",
        body: JSON.stringify({ state }),
      });
      await loadJobs();
    } catch {
      // ignore transient error
    }
  }

  const totalPages = Math.max(1, Math.ceil(totalCount / 20));

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">
            {recommendedOnly ? "Recommended Jobs" : "Discover Jobs"}
          </h1>
          <p className="text-sm text-slate-500">
            {totalCount} real job{totalCount === 1 ? "" : "s"} retrieved from configured ATS boards and public feeds
          </p>
        </div>
        <button onClick={handleDiscoverNow} disabled={discovering} className="btn-primary">
          {discovering ? <Loader2 className="h-4 w-4 animate-spin" /> : <RefreshCw className="h-4 w-4" />}
          {discovering ? "Searching Internet..." : "Discover Jobs Now"}
        </button>
      </div>

      {message && (
        <div className="rounded-lg border border-blue-200 bg-blue-50 px-4 py-2.5 text-sm text-blue-800 dark:border-blue-900 dark:bg-blue-950/40 dark:text-blue-200">
          {message}
        </div>
      )}

      {/* Search & Filters */}
      <div className="card p-4">
        <div className="grid grid-cols-1 gap-3 md:grid-cols-6">
          <div className="relative md:col-span-2">
            <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <input
              className="input pl-9"
              placeholder="Title, skill, or company..."
              value={q}
              onChange={(e) => {
                setQ(e.target.value);
                setPage(1);
              }}
            />
          </div>
          <input
            className="input"
            placeholder="City / location"
            value={locationFilter}
            onChange={(e) => {
              setLocationFilter(e.target.value);
              setPage(1);
            }}
          />
          <select
            className="input"
            value={workMode}
            onChange={(e) => {
              setWorkMode(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All Work Modes</option>
            <option value="remote">Remote</option>
            <option value="hybrid">Hybrid</option>
            <option value="onsite">Onsite</option>
          </select>
          <select
            className="input"
            value={empType}
            onChange={(e) => {
              setEmpType(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All Types</option>
            <option value="full_time">Full-Time</option>
            <option value="internship">Internship</option>
            <option value="graduate_trainee">Graduate Trainee</option>
          </select>
          <select
            className="input"
            value={sort}
            onChange={(e) => setSort(e.target.value)}
          >
            <option value="-match">Sort: Best Match</option>
            <option value="-published">Sort: Most Recent</option>
            <option value="title">Sort: Title A-Z</option>
          </select>
        </div>

        <div className="mt-3 flex flex-wrap gap-2">
          <select
            className="input w-auto text-xs"
            value={expLevel}
            onChange={(e) => {
              setExpLevel(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All Experience Levels</option>
            <option value="fresher">Fresher / Graduate</option>
            <option value="entry_level">Entry Level (0–2 yrs)</option>
            <option value="junior">Junior (1–3 yrs)</option>
            <option value="mid">Mid-Level</option>
            <option value="senior">Senior</option>
          </select>

          <select
            className="input w-auto text-xs"
            value={sourceFilter}
            onChange={(e) => {
              setSourceFilter(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All Sources</option>
            <option value="greenhouse">Greenhouse ATS</option>
            <option value="lever">Lever ATS</option>
            <option value="ashby">Ashby ATS</option>
            <option value="smartrecruiters">SmartRecruiters</option>
            <option value="workable">Workable</option>
            <option value="hn_who_is_hiring">Y Combinator / HN Who is Hiring</option>
            <option value="remotive">Remotive API</option>
            <option value="arbeitnow">Arbeitnow API</option>
            <option value="jobicy">Jobicy API</option>
            <option value="himalayas">Himalayas API</option>
            <option value="remoteok">RemoteOK API</option>
            <option value="weworkremotely_rss">We Work Remotely RSS</option>
            <option value="naukri">Naukri.com</option>
            <option value="linkedin">LinkedIn</option>
            <option value="indeed">Indeed</option>
            <option value="wellfound">Wellfound</option>
            <option value="internshala">Internshala</option>
            <option value="instahyre">Instahyre</option>
            <option value="ycombinator">Y Combinator</option>
            <option value="cutshort">Cutshort</option>
            <option value="hirist">Hirist</option>
            <option value="foundit">Foundit</option>
            <option value="glassdoor">Glassdoor</option>
            <option value="freshersworld">Freshersworld</option>
            <option value="adzuna">Adzuna India API</option>
            <option value="jsearch">JSearch (Google for Jobs)</option>
            <option value="serpapi_jobs">SerpAPI Google Jobs</option>
            <option value="jooble">Jooble India API</option>
            <option value="careerjet">Careerjet India API</option>
            <option value="company_careers">Company Careers / Imported</option>
          </select>
        </div>
      </div>

      {/* Unified India Multi-Portal Aggregator Status + URL Importer */}
      <div className="card space-y-3 p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-xs font-semibold text-slate-700 dark:text-slate-200">
            <Globe className="h-4 w-4 text-blue-600" />
            Unified India Portal Aggregators (Naukri, LinkedIn, Indeed, Internshala, Wellfound, Instahyre, YC)
          </div>
          <form onSubmit={handleImportUrl} className="flex w-full max-w-lg items-center gap-2">
            <div className="relative flex-1">
              <Link2 className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-400" />
              <input
                className="input py-1.5 pl-8 text-xs"
                type="url"
                placeholder="Paste any job URL to pull directly into this list..."
                value={importUrl}
                onChange={(e) => setImportUrl(e.target.value)}
                required
              />
            </div>
            <button type="submit" disabled={importing} className="btn-secondary shrink-0 px-3 py-1.5 text-xs">
              {importing && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
              Import Job
            </button>
          </form>
        </div>
        {aggregators.length > 0 && (
          <div className="flex flex-wrap items-center gap-2 text-[11px]">
            {aggregators.map((ag) => {
              const active = ag.automation_status === "discovery_plus_ats_apply";
              return (
                <a
                  key={ag.code}
                  href={ag.official_docs_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 font-medium transition ${
                    active
                      ? "border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-300"
                      : "border-slate-200 bg-slate-50 text-slate-600 hover:border-blue-300 dark:border-slate-700 dark:bg-slate-800/60 dark:text-slate-300"
                  }`}
                >
                  <span className={`h-1.5 w-1.5 rounded-full ${active ? "bg-emerald-500" : "bg-amber-400"}`} />
                  {ag.name}: {active ? "Connected" : "Add key in .env"}
                </a>
              );
            })}
          </div>
        )}
        <p className="text-[11px] text-slate-500">
          For login-protected Indian portals, click <strong>Login</strong> once to sign in inside your own local browser profile, then click <strong>Scan</strong> to pull real listings straight into this unified feed (or add a free aggregator API key above to <code>.env</code>).
        </p>

        {/* Selenium Authenticated Portal & Company Career Scanner */}
        {selPortals.length > 0 && (
          <div className="space-y-2 border-t border-slate-100 pt-3 dark:border-slate-800">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-xs font-semibold text-slate-700 dark:text-slate-200">
                Selenium Portal &amp; Career Scanner
                {resumeQueryInfo.query && (
                  <span className="ml-2 font-normal text-slate-500">
                    (Resume query: <code>{resumeQueryInfo.query}</code> · {resumeQueryInfo.location || "India"})
                  </span>
                )}
              </span>
              <div className="flex w-full max-w-md items-center gap-2">
                <input
                  className="input py-1 text-xs"
                  type="url"
                  placeholder="Any company careers URL (JS/SPA)..."
                  value={selCustomUrl}
                  onChange={(e) => setSelCustomUrl(e.target.value)}
                />
                <button
                  type="button"
                  disabled={!selCustomUrl.trim() || selBusyCode === "scan:company_careers"}
                  onClick={() => handleSelScan("company_careers", "Company Careers", selCustomUrl)}
                  className="btn-secondary shrink-0 px-2.5 py-1 text-xs"
                >
                  {selBusyCode === "scan:company_careers" && <Loader2 className="h-3 w-3 animate-spin" />}
                  Scan URL
                </button>
              </div>
            </div>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4">
              {selPortals.map((p) => (
                <div
                  key={p.code}
                  className="flex items-center justify-between gap-2 rounded-lg border border-slate-200 bg-slate-50/70 px-2.5 py-2 text-xs dark:border-slate-700 dark:bg-slate-800/40"
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-1 truncate font-medium">
                      <span className="truncate">{p.name}</span>
                      {p.is_custom && p.id && (
                        <button
                          type="button"
                          onClick={() => handleDeleteCustomPortal(p.id!, p.name)}
                          className="text-[10px] text-slate-400 hover:text-rose-600"
                          title="Remove remembered portal"
                        >
                          ×
                        </button>
                      )}
                    </div>
                    <div className="flex items-center gap-1 text-[10px] text-slate-500">
                      <span className={`h-1.5 w-1.5 rounded-full ${p.has_profile ? "bg-emerald-500" : "bg-amber-400"}`} />
                      {p.has_profile ? "Profile saved" : p.requires_login === false ? "Public" : "Sign in first"}
                    </div>
                  </div>
                  <div className="flex shrink-0 items-center gap-1">
                    <button
                      type="button"
                      disabled={Boolean(selBusyCode)}
                      onClick={() => handleSelLogin(p)}
                      className="rounded border border-slate-200 bg-white px-2 py-1 text-[10px] font-medium hover:bg-slate-100 disabled:opacity-50 dark:border-slate-600 dark:bg-slate-900"
                    >
                      Login
                    </button>
                    <button
                      type="button"
                      disabled={Boolean(selBusyCode)}
                      onClick={() => handleSelScan(p.code, p.name, p.default_url)}
                      className="rounded bg-blue-600 px-2 py-1 text-[10px] font-medium text-white hover:bg-blue-700 disabled:opacity-50"
                    >
                      {selBusyCode === `scan:${p.code}` ? "..." : "Scan"}
                    </button>
                  </div>
                </div>
              ))}
            </div>

            {/* Add & Remember ANY Custom Portal / Website (e.g. Cutshort, niche boards, company portals) */}
            <form onSubmit={handleAddCustomPortal} className="mt-2 grid grid-cols-1 gap-2 rounded-lg border border-dashed border-slate-300 bg-slate-50/40 p-2.5 md:grid-cols-12 dark:border-slate-700 dark:bg-slate-900/40">
              <input
                className="input py-1 text-xs md:col-span-3"
                placeholder="Add portal name (e.g. Cutshort)"
                value={newPortalName}
                onChange={(e) => setNewPortalName(e.target.value)}
                required
              />
              <input
                className="input py-1 text-xs md:col-span-5"
                type="url"
                placeholder="https://cutshort.io/jobs or any career website"
                value={newPortalUrl}
                onChange={(e) => setNewPortalUrl(e.target.value)}
                required
              />
              <label className="flex items-center gap-1.5 text-[11px] text-slate-600 md:col-span-2 dark:text-slate-300">
                <input
                  type="checkbox"
                  checked={newPortalLogin}
                  onChange={(e) => setNewPortalLogin(e.target.checked)}
                />
                Needs login
              </label>
              <button
                type="submit"
                disabled={addingPortal}
                className="btn-primary py-1 text-xs md:col-span-2"
              >
                {addingPortal && <Loader2 className="h-3 w-3 animate-spin" />}
                + Save Portal
              </button>
            </form>
          </div>
        )}
      </div>

      {/* Job Cards */}
      {loading ? (
        <div className="card flex items-center justify-center py-16">
          <Loader2 className="h-6 w-6 animate-spin text-slate-400" />
        </div>
      ) : jobs.length === 0 ? (
        <div className="card p-10 text-center">
          <Sparkles className="mx-auto mb-3 h-7 w-7 text-slate-400" />
          <p className="font-medium">No matching jobs yet</p>
          <p className="mt-1 text-sm text-slate-500">
            Upload your resume in Resume Manager or click Discover Jobs Now to pull live listings from public ATS boards and APIs.
          </p>
          <button onClick={handleDiscoverNow} disabled={discovering} className="btn-accent mt-4">
            Run Job Discovery
          </button>
        </div>
      ) : (
        <div className="space-y-3">
          {jobs.map((job) => {
            const expanded = expandedId === job.id;
            const match = job.match;
            return (
              <div key={job.id} className="card p-5 transition hover:border-slate-300 dark:hover:border-slate-700">
                <div className="flex flex-col justify-between gap-4 md:flex-row md:items-start">
                  <div className="min-w-0 flex-1 space-y-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="text-base font-semibold text-slate-900 dark:text-slate-100">
                        {job.title}
                      </h3>
                      {match && (
                        <StatusBadge
                          value={match.classification}
                          label={`${Math.round(match.overall_score)}% · ${match.classification}`}
                        />
                      )}
                      {match && match.eligibility_status !== "eligible" && (
                        <StatusBadge value={match.eligibility_status} />
                      )}
                      {job.application_status && (
                        <StatusBadge value={job.application_status} />
                      )}
                    </div>

                    <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-500">
                      <span className="font-medium text-slate-700 dark:text-slate-300">
                        {job.company_name}
                      </span>
                      <span className="inline-flex items-center gap-1">
                        <MapPin className="h-3.5 w-3.5" />
                        {job.location || "Unspecified"} ({job.work_mode})
                      </span>
                      <span className="capitalize">{job.employment_type.replace(/_/g, " ")}</span>
                      <span className="capitalize">{job.experience_level.replace(/_/g, " ")}</span>
                      {job.salary_text && <span className="font-medium text-emerald-700 dark:text-emerald-400">{job.salary_text}</span>}
                      <span className="rounded bg-slate-100 px-1.5 py-0.5 uppercase dark:bg-slate-800">
                        {job.source_code}
                      </span>
                    </div>

                    <p className="text-sm leading-relaxed text-slate-600 dark:text-slate-400">
                      {job.short_description}
                    </p>

                    {match && (match.missing_skills.length > 0 || match.mandatory_unmet.length > 0) && (
                      <div className="flex flex-wrap items-center gap-1.5 text-xs">
                        {match.confirmed_matching_skills.slice(0, 5).map((s) => (
                          <span key={s} className="rounded bg-emerald-50 px-2 py-0.5 text-emerald-700 dark:bg-emerald-950/50 dark:text-emerald-300">
                            {s}
                          </span>
                        ))}
                        {match.missing_skills.slice(0, 4).map((s) => (
                          <span key={s} className="rounded bg-rose-50 px-2 py-0.5 text-rose-700 dark:bg-rose-950/50 dark:text-rose-300">
                            Missing: {s}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>

                  {/* Action Column: Apply + Preview + Final Submit */}
                  <div className="flex shrink-0 flex-row flex-wrap items-center gap-2 md:flex-col md:items-end">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <button
                        onClick={() => onApply(job, "apply")}
                        disabled={job.application_status === "submitted"}
                        className="btn-accent px-3 py-1.5 text-xs"
                        title="Auto-fill with live browser window"
                      >
                        <Zap className="h-3.5 w-3.5" />
                        {job.application_status === "submitted"
                          ? "Applied"
                          : job.application_status === "waiting_for_info"
                            ? "Resume"
                            : "Apply"}
                      </button>

                      <button
                        onClick={() => onApply(job, "preview")}
                        disabled={job.application_status === "submitted"}
                        className="btn-secondary px-2.5 py-1.5 text-xs"
                        title="Fill form & preview every field before submitting"
                      >
                        <Eye className="h-3.5 w-3.5" />
                        Preview
                      </button>

                      <button
                        onClick={() => onApply(job, "submit")}
                        disabled={job.application_status === "submitted"}
                        className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-2.5 py-1.5 text-xs font-medium text-white transition hover:bg-emerald-700 disabled:cursor-not-allowed disabled:opacity-50"
                        title="Finally submit the application"
                      >
                        <Send className="h-3.5 w-3.5" />
                        Submit
                      </button>
                    </div>

                    <div className="flex items-center gap-1">
                      <button
                        onClick={() =>
                          updateSavedState(
                            job,
                            job.saved_state === "shortlisted" ? "clear" : "shortlisted"
                          )
                        }
                        className={`rounded-lg border p-1.5 transition ${
                          job.saved_state === "shortlisted"
                            ? "border-amber-300 bg-amber-50 text-amber-600"
                            : "border-slate-200 text-slate-400 hover:bg-slate-50 dark:border-slate-700"
                        }`}
                        title="Shortlist"
                      >
                        <Star className="h-4 w-4" />
                      </button>
                      <button
                        onClick={() =>
                          updateSavedState(job, job.saved_state === "saved" ? "clear" : "saved")
                        }
                        className={`rounded-lg border p-1.5 transition ${
                          job.saved_state === "saved"
                            ? "border-blue-300 bg-blue-50 text-blue-600"
                            : "border-slate-200 text-slate-400 hover:bg-slate-50 dark:border-slate-700"
                        }`}
                        title="Save"
                      >
                        <Bookmark className="h-4 w-4" />
                      </button>
                      <button
                        onClick={() => updateSavedState(job, "ignored")}
                        className="rounded-lg border border-slate-200 p-1.5 text-slate-400 hover:bg-slate-50 hover:text-slate-700 dark:border-slate-700"
                        title="Ignore"
                      >
                        <EyeOff className="h-4 w-4" />
                      </button>
                      <a
                        href={job.apply_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="rounded-lg border border-slate-200 p-1.5 text-slate-400 hover:bg-slate-50 hover:text-blue-600 dark:border-slate-700"
                        title="Open original posting"
                      >
                        <ExternalLink className="h-4 w-4" />
                      </a>
                    </div>

                    <button
                      onClick={() => setExpandedId(expanded ? null : job.id)}
                      className="inline-flex items-center gap-1 text-xs font-medium text-slate-500 hover:text-slate-800 dark:hover:text-slate-200"
                    >
                      Match details
                      {expanded ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
                    </button>
                  </div>
                </div>

                {expanded && match && (
                  <div className="mt-4 border-t border-slate-100 pt-4 text-xs dark:border-slate-800">
                    <p className="mb-3 text-slate-600 dark:text-slate-300">{match.explanation}</p>
                    <div className="grid grid-cols-2 gap-3 sm:grid-cols-6">
                      {[
                        ["Technical (30%)", match.technical_score],
                        ["Role (25%)", match.role_score],
                        ["Education (15%)", match.education_score],
                        ["Experience (15%)", match.experience_score],
                        ["Location (10%)", match.location_score],
                        ["Salary (5%)", match.salary_score],
                      ].map(([label, score]) => (
                        <div key={String(label)} className="rounded-lg bg-slate-50 p-2.5 dark:bg-slate-800/50">
                          <div className="text-[11px] text-slate-500">{label}</div>
                          <div className="mt-0.5 text-sm font-semibold">{Math.round(Number(score))}%</div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}

      {totalPages > 1 && (
        <div className="flex items-center justify-between text-xs text-slate-500">
          <span>
            Page {page} of {totalPages}
          </span>
          <div className="flex gap-2">
            <button
              className="btn-secondary px-3 py-1.5 text-xs"
              disabled={page <= 1}
              onClick={() => setPage((p) => p - 1)}
            >
              Previous
            </button>
            <button
              className="btn-secondary px-3 py-1.5 text-xs"
              disabled={page >= totalPages}
              onClick={() => setPage((p) => p + 1)}
            >
              Next
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
