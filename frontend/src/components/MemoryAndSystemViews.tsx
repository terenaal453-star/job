"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  Bell,
  Check,
  Download,
  ExternalLink,
  Loader2,
  Plus,
  RefreshCw,
  ShieldAlert,
  Trash2,
} from "lucide-react";
import { apiRequest, type PaginatedResponse } from "@/lib/api";
import type {
  AutomationRunRecord,
  AutomationTaskRecord,
  CompanyRecord,
  JobSourceRecord,
  MemoryEntry,
  NotificationRecord,
  UserPreferences,
} from "@/lib/types";
import { StatusBadge } from "./StatusBadge";

// ============================================================================
// Candidate Memory View
// ============================================================================

export function CandidateMemoryView() {
  const [entries, setEntries] = useState<MemoryEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState("");
  const [category, setCategory] = useState("salary_expectations");
  const [reuse, setReuse] = useState<"always" | "ask_each_time" | "never">("always");
  const [msg, setMsg] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await apiRequest<PaginatedResponse<MemoryEntry>>("/memory/");
      setEntries(res.results || []);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function handleAdd(e: React.FormEvent) {
    e.preventDefault();
    setMsg("");
    try {
      await apiRequest("/memory/", {
        method: "POST",
        body: JSON.stringify({
          original_question: question,
          answer,
          category,
          reuse_permission: reuse,
        }),
      });
      setQuestion("");
      setAnswer("");
      setMsg("Answer saved and verified in Candidate Memory.");
      await load();
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Failed to save memory answer.");
    }
  }

  async function handleDelete(id: string) {
    await apiRequest(`/memory/${id}/`, { method: "DELETE" });
    await load();
  }

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">Candidate Memory</h1>
        <p className="text-sm text-slate-500">
          Every confirmed answer is remembered and reused for equivalent questions. Passwords, OTPs, and secrets are never stored.
        </p>
      </div>

      <form onSubmit={handleAdd} className="card space-y-3 p-5">
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          <input
            className="input"
            placeholder="Application question (e.g. What is your expected salary?)"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            required
          />
          <input
            className="input"
            placeholder="Verified answer (e.g. 9 LPA)"
            value={answer}
            onChange={(e) => setAnswer(e.target.value)}
            required
          />
        </div>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap gap-2">
            <select className="input w-auto text-xs" value={category} onChange={(e) => setCategory(e.target.value)}>
              <option value="salary_expectations">Salary Expectations</option>
              <option value="availability">Availability / Notice Period</option>
              <option value="preferred_locations">Preferred Locations</option>
              <option value="work_authorization">Work Authorization</option>
              <option value="employment_declarations">Employment Declarations</option>
              <option value="education">Education</option>
              <option value="other">Other</option>
            </select>
            <select
              className="input w-auto text-xs"
              value={reuse}
              onChange={(e) => setReuse(e.target.value as "always" | "ask_each_time" | "never")}
            >
              <option value="always">Auto-reuse on equivalent questions</option>
              <option value="ask_each_time">Ask confirmation each time</option>
              <option value="never">Do not reuse</option>
            </select>
          </div>
          <button type="submit" className="btn-primary">
            <Plus className="h-4 w-4" /> Save Verified Answer
          </button>
        </div>
      </form>

      {msg && <div className="rounded-lg border border-blue-200 bg-blue-50 px-4 py-2 text-sm text-blue-800">{msg}</div>}

      <div className="card divide-y divide-slate-100 dark:divide-slate-800">
        {loading ? (
          <div className="flex justify-center py-10">
            <Loader2 className="h-6 w-6 animate-spin text-slate-400" />
          </div>
        ) : entries.length === 0 ? (
          <div className="p-10 text-center text-sm text-slate-500">
            No saved answers yet. Answers you provide during applications will appear here automatically.
          </div>
        ) : (
          entries.map((entry) => (
            <div key={entry.id} className="flex items-start justify-between gap-4 p-4">
              <div className="space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-sm font-medium">{entry.original_question}</span>
                  <StatusBadge value={entry.verification_status} />
                  {entry.is_sensitive && (
                    <span className="inline-flex items-center gap-1 rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-medium text-amber-800">
                      <ShieldAlert className="h-3 w-3" /> Sensitive
                    </span>
                  )}
                </div>
                <p className="text-sm text-slate-700 dark:text-slate-300">{entry.answer}</p>
                <p className="text-xs text-slate-400">
                  Category: {entry.category.replace(/_/g, " ")} · Reuse: {entry.reuse_permission.replace(/_/g, " ")} · Used {entry.application_history?.length || 0} time(s)
                </p>
              </div>
              <button
                onClick={() => handleDelete(entry.id)}
                className="rounded p-1.5 text-slate-400 hover:text-rose-600"
              >
                <Trash2 className="h-4 w-4" />
              </button>
            </div>
          ))
        )}
      </div>
    </div>
  );
}

// ============================================================================
// Company Tracker View
// ============================================================================

export function CompanyTrackerView() {
  const [companies, setCompanies] = useState<CompanyRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [name, setName] = useState("");
  const [careersUrl, setCareersUrl] = useState("");
  const [scanningId, setScanningId] = useState("");
  const [msg, setMsg] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await apiRequest<PaginatedResponse<CompanyRecord>>("/companies/?page_size=100");
      setCompanies(res.results || []);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function handleAdd(e: React.FormEvent) {
    e.preventDefault();
    setMsg("");
    try {
      const res = await apiRequest<CompanyRecord>("/companies/", {
        method: "POST",
        body: JSON.stringify({ name, careers_url: careersUrl }),
      });
      setMsg(`Added ${res.name}. Auto-detected ATS: ${res.ats_platform}.`);
      setName("");
      setCareersUrl("");
      await load();
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Could not add company.");
    }
  }

  async function scanCompany(id: string) {
    setScanningId(id);
    setMsg("");
    try {
      const res = await apiRequest<{ new_jobs: number; total_jobs_fetched: number; error: string }>(
        `/companies/${id}/scan/`,
        { method: "POST" }
      );
      setMsg(
        res.error
          ? `Connector reported error: ${res.error}`
          : `Scan complete: ${res.new_jobs} new jobs (${res.total_jobs_fetched} active fetched).`
      );
      await load();
    } finally {
      setScanningId("");
    }
  }

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">Company Tracker</h1>
        <p className="text-sm text-slate-500">
          Direct company career-page registry. JobPilot auto-detects Greenhouse, Lever, Ashby, SmartRecruiters, Workable, and JSON-LD feeds.
        </p>
      </div>

      <form onSubmit={handleAdd} className="card grid grid-cols-1 gap-3 p-4 md:grid-cols-4">
        <input
          className="input"
          placeholder="Company name"
          value={name}
          onChange={(e) => setName(e.target.value)}
          required
        />
        <input
          className="input md:col-span-2"
          placeholder="Careers URL (e.g. https://boards.greenhouse.io/company)"
          value={careersUrl}
          onChange={(e) => setCareersUrl(e.target.value)}
          required
        />
        <button type="submit" className="btn-primary">
          <Plus className="h-4 w-4" /> Add Company
        </button>
      </form>

      {msg && <div className="rounded-lg border border-blue-200 bg-blue-50 px-4 py-2 text-sm text-blue-800">{msg}</div>}

      <div className="card overflow-x-auto">
        {loading ? (
          <div className="flex justify-center py-10">
            <Loader2 className="h-6 w-6 animate-spin text-slate-400" />
          </div>
        ) : (
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-100 bg-slate-50/70 text-xs uppercase text-slate-500 dark:border-slate-800 dark:bg-slate-800/40">
              <tr>
                <th className="px-4 py-3">Company</th>
                <th className="px-4 py-3">ATS Platform</th>
                <th className="px-4 py-3">Jobs</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {companies.map((c) => (
                <tr key={c.id}>
                  <td className="px-4 py-3">
                    <div className="font-medium">{c.name}</div>
                    <div className="text-xs text-slate-500">{c.industry || c.careers_url}</div>
                  </td>
                  <td className="px-4 py-3 text-xs uppercase">{c.ats_platform}</td>
                  <td className="px-4 py-3 text-xs font-medium">{c.available_jobs_count}</td>
                  <td className="px-4 py-3">
                    <StatusBadge value={c.connector_status} />
                    {c.last_error && (
                      <div className="mt-1 max-w-xs truncate text-[10px] text-rose-500" title={c.last_error}>
                        {c.last_error}
                      </div>
                    )}
                  </td>
                  <td className="px-4 py-3 text-right">
                    <div className="inline-flex items-center gap-2">
                      <button
                        onClick={() => scanCompany(c.id)}
                        disabled={scanningId === c.id}
                        className="btn-secondary px-2.5 py-1 text-xs"
                      >
                        {scanningId === c.id ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : "Scan Now"}
                      </button>
                      {c.careers_url && (
                        <a href={c.careers_url} target="_blank" rel="noopener noreferrer" className="text-slate-400 hover:text-blue-600">
                          <ExternalLink className="h-4 w-4" />
                        </a>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}

// ============================================================================
// Automation Center + Portal Capability Registry
// ============================================================================

export function AutomationCenterView() {
  const [tasks, setTasks] = useState<AutomationTaskRecord[]>([]);
  const [runs, setRuns] = useState<AutomationRunRecord[]>([]);
  const [sources, setSources] = useState<JobSourceRecord[]>([]);
  const [running, setRunning] = useState(false);
  const [loading, setLoading] = useState(true);
  const [msg, setMsg] = useState("");
  const [selPortal, setSelPortal] = useState("linkedin");
  const [selUrl, setSelUrl] = useState("https://www.linkedin.com/jobs/");
  const [selBusy, setSelBusy] = useState(false);
  const [selMsg, setSelMsg] = useState("");

  const PORTAL_PRESETS: Record<string, string> = {
    linkedin: "https://www.linkedin.com/jobs/",
    naukri: "https://www.naukri.com/software-engineer-jobs",
    wellfound: "https://wellfound.com/jobs",
    indeed: "https://in.indeed.com/jobs?q=software+engineer",
    internshala: "https://internshala.com/jobs/",
    instahyre: "https://www.instahyre.com/search-jobs/",
    ycombinator: "https://www.workatastartup.com/jobs",
    company_careers: "",
  };

  async function openSeleniumLogin() {
    setSelBusy(true);
    setSelMsg("");
    try {
      const res = await apiRequest<{ message: string }>("/browser/selenium/open-login/", {
        method: "POST",
        body: JSON.stringify({ portal_code: selPortal, url: selUrl }),
      });
      setSelMsg(res.message);
    } catch (err) {
      setSelMsg(err instanceof Error ? err.message : "Could not launch login browser.");
    } finally {
      setSelBusy(false);
    }
  }

  async function scanWithSelenium() {
    setSelBusy(true);
    setSelMsg("");
    try {
      const res = await apiRequest<{ message: string }>("/browser/selenium/scan-url/", {
        method: "POST",
        body: JSON.stringify({ portal_code: selPortal, url: selUrl }),
      });
      setSelMsg(res.message);
    } catch (err) {
      setSelMsg(err instanceof Error ? err.message : "Selenium scan failed.");
    } finally {
      setSelBusy(false);
    }
  }

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [tRes, rRes, sRes] = await Promise.all([
        apiRequest<PaginatedResponse<AutomationTaskRecord>>("/notifications/tasks/"),
        apiRequest<PaginatedResponse<AutomationRunRecord>>("/notifications/runs/"),
        apiRequest<PaginatedResponse<JobSourceRecord>>("/sources/?page_size=100"),
      ]);
      setTasks(tRes.results || []);
      setRuns(rRes.results || []);
      setSources(sRes.results || []);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function runNow() {
    setRunning(true);
    setMsg("");
    try {
      const res = await apiRequest<{ latest_run?: AutomationRunRecord }>("/notifications/run-now/", {
        method: "POST",
        body: JSON.stringify({ sync: true }),
      });
      setMsg(
        res.latest_run
          ? `Run completed: ${res.latest_run.new_jobs_found} new jobs, ${res.latest_run.matches_updated} matches updated.`
          : "Discovery run completed."
      );
      await load();
    } finally {
      setRunning(false);
    }
  }

  async function toggleTaskPause(task: AutomationTaskRecord) {
    await apiRequest(`/notifications/tasks/${task.id}/`, {
      method: "PATCH",
      body: JSON.stringify({ is_paused: !task.is_paused }),
    });
    await load();
  }

  if (loading) {
    return (
      <div className="card flex justify-center py-12">
        <Loader2 className="h-6 w-6 animate-spin text-slate-400" />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Automation Center</h1>
          <p className="text-sm text-slate-500">
            Scheduled backend job discovery, execution history, and transparent portal capability registry.
          </p>
        </div>
        <button onClick={runNow} disabled={running} className="btn-primary">
          {running ? <Loader2 className="h-4 w-4 animate-spin" /> : <RefreshCw className="h-4 w-4" />}
          Run Discovery Now
        </button>
      </div>

      {msg && <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2 text-sm text-emerald-800">{msg}</div>}

      {/* Selenium Authenticated Browser Session & Career-Page Scanner */}
      <div className="card space-y-3 p-5">
        <div>
          <h2 className="text-sm font-semibold">Selenium Authenticated Session &amp; Career-Page Scanner</h2>
          <p className="text-xs text-slate-500">
            For login-protected Indian portals (LinkedIn, Naukri, Wellfound, Indeed, Internshala, Instahyre, YC) or JS-rendered company career pages:
            open a local visible browser window to sign in manually (zero passwords stored), then scan visible listings directly into Discover Jobs.
          </p>
        </div>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-4">
          <select
            className="input text-xs"
            value={selPortal}
            onChange={(e) => {
              const code = e.target.value;
              setSelPortal(code);
              if (PORTAL_PRESETS[code]) setSelUrl(PORTAL_PRESETS[code]);
            }}
          >
            <option value="linkedin">LinkedIn Jobs</option>
            <option value="naukri">Naukri.com</option>
            <option value="wellfound">Wellfound</option>
            <option value="indeed">Indeed India</option>
            <option value="internshala">Internshala</option>
            <option value="instahyre">Instahyre</option>
            <option value="ycombinator">Y Combinator (Work at a Startup)</option>
            <option value="company_careers">Custom Company Career Page</option>
          </select>
          <input
            className="input text-xs md:col-span-2"
            type="url"
            placeholder="https://company.com/careers or portal search URL"
            value={selUrl}
            onChange={(e) => setSelUrl(e.target.value)}
          />
          <div className="flex gap-2">
            <button type="button" onClick={openSeleniumLogin} disabled={selBusy || !selUrl} className="btn-secondary flex-1 px-2 py-1.5 text-xs">
              Open Login
            </button>
            <button type="button" onClick={scanWithSelenium} disabled={selBusy || !selUrl} className="btn-accent flex-1 px-2 py-1.5 text-xs">
              {selBusy && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
              Scan Jobs
            </button>
          </div>
        </div>
        {selMsg && (
          <div className="rounded-lg border border-blue-200 bg-blue-50 px-3 py-2 text-xs text-blue-800 dark:border-blue-900 dark:bg-blue-950/40 dark:text-blue-200">
            {selMsg}
          </div>
        )}
      </div>

      <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
        <div className="card p-5">
          <h2 className="mb-3 text-sm font-semibold">Scheduled Tasks</h2>
          <div className="space-y-2.5">
            {tasks.map((t) => (
              <div key={t.id} className="flex items-center justify-between rounded-lg border border-slate-100 p-3 text-xs dark:border-slate-800">
                <div>
                  <div className="font-medium">{t.name}</div>
                  <div className="text-slate-500">Schedule: {t.schedule} · {t.is_paused ? "Paused" : "Active"}</div>
                </div>
                <button onClick={() => toggleTaskPause(t)} className="btn-secondary px-2.5 py-1 text-xs">
                  {t.is_paused ? "Resume" : "Pause"}
                </button>
              </div>
            ))}
          </div>
        </div>

        <div className="card p-5">
          <h2 className="mb-3 text-sm font-semibold">Recent Runs</h2>
          {runs.length === 0 ? (
            <p className="text-xs text-slate-500">No discovery runs recorded yet.</p>
          ) : (
            <div className="space-y-2">
              {runs.slice(0, 6).map((r) => (
                <div key={r.id} className="flex items-center justify-between rounded-lg bg-slate-50 px-3 py-2 text-xs dark:bg-slate-800/40">
                  <div>
                    <span className="font-medium capitalize">{r.trigger.replace(/_/g, " ")}</span>{" "}
                    <span className="text-slate-500">
                      · {r.new_jobs_found} new, {r.matches_updated} matched
                    </span>
                  </div>
                  <StatusBadge value={r.status} />
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Transparent Portal Capability Registry */}
      <div className="card overflow-x-auto">
        <div className="border-b border-slate-100 px-5 py-4 dark:border-slate-800">
          <h2 className="text-sm font-semibold">Portal & ATS Capability Registry</h2>
          <p className="text-xs text-slate-500">
            Accurate disclosure of discovery, form detection, form fill, submission automation, and limitations for every source.
          </p>
        </div>
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-50/70 uppercase text-slate-500 dark:bg-slate-800/40">
            <tr>
              <th className="px-4 py-2.5">Source</th>
              <th className="px-4 py-2.5">Discovery</th>
              <th className="px-4 py-2.5">Form Fill</th>
              <th className="px-4 py-2.5">Auto Submit</th>
              <th className="px-4 py-2.5">Auth</th>
              <th className="px-4 py-2.5">Limitations</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
            {sources.map((s) => (
              <tr key={s.id}>
                <td className="px-4 py-2.5">
                  <div className="font-medium">{s.name}</div>
                  <div className="text-[10px] text-slate-400">{s.category.replace(/_/g, " ")}</div>
                </td>
                <td className="px-4 py-2.5">{s.discovery_supported ? "Yes" : "No"}</td>
                <td className="px-4 py-2.5">{s.form_filling_supported ? "Yes" : "No"}</td>
                <td className="px-4 py-2.5">{s.submission_supported ? "Supported" : "Handoff"}</td>
                <td className="px-4 py-2.5">{s.auth_required ? "Required" : "None"}</td>
                <td className="max-w-xs px-4 py-2.5 text-slate-500">{s.known_limitations}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

// ============================================================================
// Notifications View
// ============================================================================

export function NotificationsView({ onReadChange }: { onReadChange?: () => void }) {
  const [items, setItems] = useState<NotificationRecord[]>([]);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await apiRequest<PaginatedResponse<NotificationRecord>>("/notifications/");
      setItems(res.results || []);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function markAllRead() {
    await apiRequest("/notifications/mark-read/", { method: "POST" });
    await load();
    onReadChange?.();
  }

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Notifications</h1>
          <p className="text-sm text-slate-500">Discovery updates, missing-info prompts, and verified submissions</p>
        </div>
        <button onClick={markAllRead} className="btn-secondary">
          <Check className="h-4 w-4" /> Mark All Read
        </button>
      </div>
      <div className="card divide-y divide-slate-100 dark:divide-slate-800">
        {loading ? (
          <div className="flex justify-center py-10">
            <Loader2 className="h-6 w-6 animate-spin text-slate-400" />
          </div>
        ) : items.length === 0 ? (
          <div className="p-10 text-center text-sm text-slate-500">
            <Bell className="mx-auto mb-2 h-6 w-6 text-slate-300" />
            No notifications yet.
          </div>
        ) : (
          items.map((n) => (
            <div key={n.id} className={`p-4 ${n.is_read ? "opacity-75" : "bg-blue-50/30 dark:bg-blue-950/10"}`}>
              <div className="flex items-center justify-between gap-2">
                <span className="text-sm font-medium">{n.title}</span>
                <span className="text-[11px] text-slate-400">
                  {new Date(n.created_at).toLocaleString()}
                </span>
              </div>
              <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">{n.message}</p>
            </div>
          ))
        )}
      </div>
    </div>
  );
}

// ============================================================================
// Settings View (Editable Target Preferences, Weights, AI Privacy, Export)
// ============================================================================

export function SettingsView({ onPreferencesSaved }: { onPreferencesSaved?: (p: UserPreferences) => void }) {
  const [prefs, setPrefs] = useState<UserPreferences | null>(null);
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState("");

  useEffect(() => {
    apiRequest<UserPreferences>("/auth/preferences/").then(setPrefs);
  }, []);

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    if (!prefs) return;
    setSaving(true);
    setMsg("");
    try {
      const updated = await apiRequest<UserPreferences>("/auth/preferences/", {
        method: "PATCH",
        body: JSON.stringify(prefs),
      });
      setPrefs(updated);
      onPreferencesSaved?.(updated);
      setMsg("Preferences updated. Note: these are editable job-search preferences, never treated as verified resume facts.");
    } finally {
      setSaving(false);
    }
  }

  if (!prefs) {
    return (
      <div className="card flex justify-center py-12">
        <Loader2 className="h-6 w-6 animate-spin text-slate-400" />
      </div>
    );
  }

  return (
    <form onSubmit={handleSave} className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Settings & Preferences</h1>
          <p className="text-sm text-slate-500">
            Configure target roles, locations, salary range, matching weights, schedule, and AI provider privacy.
          </p>
        </div>
        <button type="submit" disabled={saving} className="btn-primary">
          {saving && <Loader2 className="h-4 w-4 animate-spin" />} Save Settings
        </button>
      </div>

      {msg && <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2 text-sm text-emerald-800">{msg}</div>}

      <div className="card grid grid-cols-1 gap-4 p-5 md:grid-cols-2">
        <div>
          <label className="mb-1 block text-xs font-medium text-slate-500">Primary Location</label>
          <input
            className="input"
            value={prefs.primary_location}
            onChange={(e) => setPrefs({ ...prefs, primary_location: e.target.value })}
          />
        </div>
        <div>
          <label className="mb-1 block text-xs font-medium text-slate-500">Preferred Locations (comma-separated)</label>
          <input
            className="input"
            value={prefs.preferred_locations.join(", ")}
            onChange={(e) =>
              setPrefs({
                ...prefs,
                preferred_locations: e.target.value.split(",").map((s) => s.trim()).filter(Boolean),
              })
            }
          />
        </div>
        <div>
          <label className="mb-1 block text-xs font-medium text-slate-500">Salary Min (LPA)</label>
          <input
            className="input"
            type="number"
            step="0.5"
            value={prefs.salary_min_lpa}
            onChange={(e) => setPrefs({ ...prefs, salary_min_lpa: Number(e.target.value) })}
          />
        </div>
        <div>
          <label className="mb-1 block text-xs font-medium text-slate-500">Salary Max (LPA)</label>
          <input
            className="input"
            type="number"
            step="0.5"
            value={prefs.salary_max_lpa}
            onChange={(e) => setPrefs({ ...prefs, salary_max_lpa: Number(e.target.value) })}
          />
        </div>
        <div>
          <label className="mb-1 block text-xs font-medium text-slate-500">Search Schedule</label>
          <select
            className="input"
            value={prefs.search_schedule}
            onChange={(e) =>
              setPrefs({ ...prefs, search_schedule: e.target.value as UserPreferences["search_schedule"] })
            }
          >
            <option value="every_6h">Every 6 hours</option>
            <option value="every_12h">Every 12 hours</option>
            <option value="daily">Daily</option>
            <option value="manual">Manual only</option>
          </select>
        </div>
        <div>
          <label className="mb-1 block text-xs font-medium text-slate-500">AI Provider</label>
          <select
            className="input"
            value={prefs.ai_provider}
            onChange={(e) => setPrefs({ ...prefs, ai_provider: e.target.value as UserPreferences["ai_provider"] })}
          >
            <option value="local">Local Deterministic + Embeddings (No key needed)</option>
            <option value="ollama">Local Ollama Server</option>
            <option value="openai">External OpenAI-Compatible API</option>
          </select>
        </div>
        <div>
          <label className="mb-1 block text-xs font-medium text-slate-500">Browser Automation Engine</label>
          <select
            className="input"
            value={prefs.browser_engine || "playwright"}
            onChange={(e) =>
              setPrefs({ ...prefs, browser_engine: e.target.value as "playwright" | "selenium" })
            }
          >
            <option value="playwright">Playwright Chromium (Default — fast &amp; reliable)</option>
            <option value="selenium">Selenium WebDriver (Persistent user login profile)</option>
          </select>
        </div>
        <div className="md:col-span-2 flex flex-wrap gap-6 pt-1 text-sm">
          <label className="inline-flex items-center gap-2">
            <input
              type="checkbox"
              checked={prefs.auto_submit_when_confident}
              onChange={(e) => setPrefs({ ...prefs, auto_submit_when_confident: e.target.checked })}
            />
            Auto-submit when all required fields are filled & permitted
          </label>
          <label className="inline-flex items-center gap-2">
            <input
              type="checkbox"
              checked={prefs.open_to_remote}
              onChange={(e) => setPrefs({ ...prefs, open_to_remote: e.target.checked })}
            />
            Open to remote roles
          </label>
          <label className="inline-flex items-center gap-2">
            <input
              type="checkbox"
              checked={prefs.allow_external_ai}
              onChange={(e) => setPrefs({ ...prefs, allow_external_ai: e.target.checked })}
            />
            Allow external AI for PII (off by default)
          </label>
        </div>
      </div>

      <div className="card p-5">
        <h2 className="mb-3 text-sm font-semibold">Matching Weights</h2>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-6">
          {(
            [
              ["weight_technical", "Technical"],
              ["weight_role", "Role"],
              ["weight_education", "Education"],
              ["weight_experience", "Experience"],
              ["weight_location", "Location"],
              ["weight_salary", "Salary"],
            ] as const
          ).map(([k, lbl]) => (
            <div key={k}>
              <label className="mb-1 block text-xs text-slate-500">{lbl} (%)</label>
              <input
                className="input"
                type="number"
                min={0}
                max={100}
                value={prefs[k]}
                onChange={(e) => setPrefs({ ...prefs, [k]: Number(e.target.value) })}
              />
            </div>
          ))}
        </div>
      </div>

      <div className="card flex flex-wrap items-center justify-between gap-3 p-5">
        <div>
          <h2 className="text-sm font-semibold">Data Privacy & Export</h2>
          <p className="text-xs text-slate-500">Export your complete JobPilot personal data JSON anytime.</p>
        </div>
        <a href="/api/v1/auth/export/" className="btn-secondary">
          <Download className="h-4 w-4" /> Export Personal Data (JSON)
        </a>
      </div>
    </form>
  );
}
