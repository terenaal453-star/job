"use client";

import React, { useCallback, useEffect, useState } from "react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  Bell,
  Brain,
  Briefcase,
  Building2,
  ClipboardList,
  Compass,
  Cpu,
  FileText,
  LayoutDashboard,
  LogOut,
  Moon,
  Settings,
  ShieldCheck,
  Sparkles,
  Sun,
  User as UserIcon,
} from "lucide-react";
import { apiRequest } from "@/lib/api";
import type {
  ApplicationRecord,
  DashboardOverview,
  Job,
} from "@/lib/types";
import { useAuth } from "@/components/AuthProvider";
import { ApplicationsView } from "@/components/ApplicationsView";
import { JobsView } from "@/components/JobsView";

const ApplyModal = dynamic(
  () => import("@/components/ApplyModal").then((m) => m.ApplyModal),
  { ssr: false }
);
import {
  AutomationCenterView,
  CandidateMemoryView,
  CompanyTrackerView,
  NotificationsView,
  SettingsView,
} from "@/components/MemoryAndSystemViews";
import {
  CandidateProfileView,
  ResumeManagerView,
} from "@/components/ResumeAndProfileViews";
import { StatusBadge } from "@/components/StatusBadge";

type NavKey =
  | "overview"
  | "discover"
  | "recommended"
  | "applications"
  | "resumes"
  | "profile"
  | "memory"
  | "automation"
  | "companies"
  | "notifications"
  | "settings";

const NAV_ITEMS: Array<{ key: NavKey; label: string; icon: React.ComponentType<{ className?: string }> }> = [
  { key: "overview", label: "Overview", icon: LayoutDashboard },
  { key: "discover", label: "Discover Jobs", icon: Compass },
  { key: "recommended", label: "Recommended Jobs", icon: Sparkles },
  { key: "applications", label: "Applications", icon: ClipboardList },
  { key: "resumes", label: "Resume Manager", icon: FileText },
  { key: "profile", label: "Candidate Profile", icon: UserIcon },
  { key: "memory", label: "Candidate Memory", icon: Brain },
  { key: "automation", label: "Automation Center", icon: Cpu },
  { key: "companies", label: "Company Tracker", icon: Building2 },
  { key: "notifications", label: "Notifications", icon: Bell },
  { key: "settings", label: "Settings", icon: Settings },
];

export function DashboardApp() {
  const { user, logout } = useAuth();
  const router = useRouter();
  const [backendError, setBackendError] = useState("");
  const [activeNav, setActiveNav] = useState<NavKey>("overview");
  const [darkMode, setDarkMode] = useState(Boolean(user?.preferences?.dark_mode));
  const [overview, setOverview] = useState<DashboardOverview | null>(null);
  const [refreshSignal, setRefreshSignal] = useState(0);

  // Active one-click apply modal state
  const [applyTarget, setApplyTarget] = useState<{
    job: Job;
    app?: ApplicationRecord | null;
    mode?: "apply" | "preview" | "submit";
  } | null>(null);

  useEffect(() => {
    if (darkMode) document.documentElement.classList.add("dark");
    else document.documentElement.classList.remove("dark");
  }, [darkMode]);

  const loadOverview = useCallback(async () => {
    try {
      const data = await apiRequest<DashboardOverview>("/analytics/overview/");
      setOverview(data);
      setBackendError("");
    } catch (err) {
      if (err && typeof err === "object" && "status" in err && (err as { status: number }).status === 401) {
        return;
      }
      setBackendError(
        err instanceof Error
          ? `Could not load dashboard metrics (${err.message}).`
          : "Could not load dashboard metrics."
      );
    }
  }, []);

  useEffect(() => {
    loadOverview();
  }, [loadOverview, refreshSignal]);

  async function toggleDarkMode() {
    const next = !darkMode;
    setDarkMode(next);
    apiRequest("/auth/preferences/", {
      method: "PATCH",
      body: JSON.stringify({ dark_mode: next }),
    }).catch(() => {});
  }

  async function handleLogout() {
    await logout();
    router.replace("/signin");
  }

  const metrics = overview?.metrics || {};
  const unread = metrics.unread_notifications || 0;

  return (
    <div className="flex min-h-screen bg-slate-50 dark:bg-slate-950">
      {/* Sidebar */}
      <aside className="hidden w-64 shrink-0 flex-col border-r border-slate-200/80 bg-white dark:border-slate-800 dark:bg-slate-900 lg:flex">
        <div className="flex items-center gap-2.5 border-b border-slate-100 px-5 py-4 dark:border-slate-800">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900">
            <Briefcase className="h-4 w-4" />
          </div>
          <div>
            <div className="text-sm font-semibold leading-tight">JobPilot</div>
            <div className="text-[11px] text-slate-400">Personal Job Agent</div>
          </div>
        </div>

        <nav className="flex-1 space-y-0.5 px-3 py-3">
          {NAV_ITEMS.map(({ key, label, icon: Icon }) => {
            const active = activeNav === key;
            return (
              <button
                key={key}
                onClick={() => setActiveNav(key)}
                className={`flex w-full items-center justify-between rounded-lg px-3 py-2 text-left text-sm font-medium transition ${
                  active
                    ? "bg-slate-100 text-slate-900 dark:bg-slate-800 dark:text-slate-100"
                    : "text-slate-600 hover:bg-slate-50 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-slate-800/50 dark:hover:text-slate-100"
                }`}
              >
                <span className="flex items-center gap-2.5">
                  <Icon className="h-4 w-4" />
                  {label}
                </span>
                {key === "notifications" && unread > 0 && (
                  <span className="rounded-full bg-blue-600 px-1.5 py-0.5 text-[10px] font-semibold text-white">
                    {unread}
                  </span>
                )}
              </button>
            );
          })}

          <Link
            href="/settings/security"
            className="flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-sm font-medium text-slate-600 transition hover:bg-slate-50 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-slate-800/50 dark:hover:text-slate-100"
          >
            <ShieldCheck className="h-4 w-4" />
            Account Security
          </Link>
        </nav>

        <div className="border-t border-slate-100 p-4 dark:border-slate-800">
          <div className="mb-3 truncate text-xs">
            <div className="font-medium">{user?.full_name || user?.username}</div>
            <div className="truncate text-slate-400">{user?.email}</div>
          </div>
          <div className="flex items-center gap-2">
            <button onClick={toggleDarkMode} className="btn-secondary flex-1 py-1.5 text-xs">
              {darkMode ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
              {darkMode ? "Light" : "Dark"}
            </button>
            <button
              onClick={handleLogout}
              className="btn-secondary flex-1 py-1.5 text-xs text-red-600 hover:bg-red-50 dark:text-red-400 dark:hover:bg-red-950/30"
              title="Sign out"
            >
              <LogOut className="h-3.5 w-3.5" />
              Logout
            </button>
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Mobile Nav Header */}
        <header className="flex items-center justify-between gap-2 border-b border-slate-200 bg-white px-4 py-3 dark:border-slate-800 dark:bg-slate-900 lg:hidden">
          <div className="flex items-center gap-2 font-semibold">
            <Briefcase className="h-4 w-4" /> JobPilot
          </div>
          <div className="flex items-center gap-2">
            <select
              className="input w-auto py-1 text-xs"
              value={activeNav}
              onChange={(e) => setActiveNav(e.target.value as NavKey)}
            >
              {NAV_ITEMS.map((i) => (
                <option key={i.key} value={i.key}>
                  {i.label}
                </option>
              ))}
            </select>
            <Link href="/settings/security" className="btn-secondary px-2 py-1 text-xs" title="Security">
              <ShieldCheck className="h-3.5 w-3.5" />
            </Link>
            <button onClick={handleLogout} className="btn-secondary px-2 py-1 text-xs text-red-600" title="Logout">
              <LogOut className="h-3.5 w-3.5" />
            </button>
          </div>
        </header>

        <main className="mx-auto w-full max-w-6xl flex-1 p-5 md:p-8">
          {backendError && (
            <div className="mb-4 rounded-lg border border-amber-200 bg-amber-50 px-4 py-2.5 text-sm text-amber-800 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-300">
              {backendError}
            </div>
          )}
          {activeNav === "overview" && (
            <div className="space-y-6">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h1 className="text-2xl font-semibold tracking-tight">Overview</h1>
                  <p className="text-sm text-slate-500">
                    Welcome back, {user?.full_name || user?.username}. Live metrics scoped strictly to your account.
                  </p>
                </div>
                <div className="flex gap-2">
                  <button onClick={() => setActiveNav("resumes")} className="btn-secondary">
                    <FileText className="h-4 w-4" /> Upload Resume
                  </button>
                  <button onClick={() => setActiveNav("discover")} className="btn-primary">
                    <Compass className="h-4 w-4" /> Discover Jobs
                  </button>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-4 md:grid-cols-5">
                {[
                  ["Jobs Discovered", metrics.jobs_discovered ?? 0],
                  ["New (7 days)", metrics.new_jobs_7d ?? 0],
                  ["Relevant Matches", metrics.relevant_matches ?? 0],
                  ["Shortlisted", metrics.jobs_shortlisted ?? 0],
                  ["Submitted", metrics.applications_submitted ?? 0],
                  ["In Progress", metrics.applications_in_progress ?? 0],
                  ["Awaiting Info", metrics.applications_awaiting_info ?? 0],
                  ["Failed", metrics.failed_applications ?? 0],
                  ["Interviews", metrics.interviews ?? 0],
                  ["Offers", metrics.offers ?? 0],
                ].map(([label, val]) => (
                  <div key={String(label)} className="card p-4">
                    <div className="text-xs font-medium text-slate-500">{label}</div>
                    <div className="mt-1.5 text-2xl font-semibold tracking-tight">{val}</div>
                  </div>
                ))}
              </div>

              <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
                <div className="card p-5">
                  <h2 className="mb-3 text-sm font-semibold">Recent Applications</h2>
                  {(overview?.recent_applications || []).length === 0 ? (
                    <p className="text-xs text-slate-500">No applications yet. Click Apply on any job to start.</p>
                  ) : (
                    <div className="space-y-2">
                      {overview?.recent_applications.map((a) => (
                        <div key={a.id} className="flex items-center justify-between rounded-lg bg-slate-50 px-3 py-2 text-xs dark:bg-slate-800/40">
                          <div>
                            <div className="font-medium">{a.job__title}</div>
                            <div className="text-slate-500">{a.job__company__name}</div>
                          </div>
                          <StatusBadge value={a.status} />
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                <div className="card p-5">
                  <h2 className="mb-3 text-sm font-semibold">Active Discovery Sources</h2>
                  {(overview?.top_sources || []).length === 0 ? (
                    <p className="text-xs text-slate-500">Run discovery to populate jobs from real ATS boards and APIs.</p>
                  ) : (
                    <div className="space-y-2">
                      {overview?.top_sources.map((s) => (
                        <div key={s.source_code} className="flex items-center justify-between rounded-lg bg-slate-50 px-3 py-2 text-xs dark:bg-slate-800/40">
                          <span className="font-medium uppercase">{s.source_code}</span>
                          <span className="text-slate-500">{s.count} jobs</span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            </div>
          )}

          {activeNav === "discover" && (
            <JobsView
              refreshSignal={refreshSignal}
              onApply={(job, mode) => setApplyTarget({ job, mode: mode || "apply" })}
            />
          )}

          {activeNav === "recommended" && (
            <JobsView
              recommendedOnly
              refreshSignal={refreshSignal}
              onApply={(job, mode) => setApplyTarget({ job, mode: mode || "apply" })}
            />
          )}

          {activeNav === "applications" && (
            <ApplicationsView
              refreshSignal={refreshSignal}
              onResumeApplication={(app) =>
                setApplyTarget({
                  job: {
                    id: app.job,
                    title: app.job_title,
                    company: "",
                    company_name: app.company_name,
                    company_industry: "",
                    location: app.job_location,
                    city: "",
                    country: "",
                    work_mode: "",
                    employment_type: "",
                    experience_level: "",
                    min_experience_years: 0,
                    max_experience_years: null,
                    salary_text: "",
                    salary_min_lpa: null,
                    salary_max_lpa: null,
                    published_at: null,
                    discovered_at: "",
                    source_code: app.job_source,
                    ats_platform: app.job_ats,
                    apply_url: app.job_apply_url,
                    skills_required: [],
                    is_active: true,
                    short_description: "",
                    match: null,
                    saved_state: null,
                    application_status: app.status,
                    application_id: app.id,
                  },
                  app,
                })
              }
            />
          )}

          {activeNav === "resumes" && (
            <ResumeManagerView onProfileUpdated={() => setRefreshSignal((s) => s + 1)} />
          )}

          {activeNav === "profile" && <CandidateProfileView />}

          {activeNav === "memory" && <CandidateMemoryView />}

          {activeNav === "automation" && <AutomationCenterView />}

          {activeNav === "companies" && <CompanyTrackerView />}

          {activeNav === "notifications" && (
            <NotificationsView onReadChange={() => setRefreshSignal((s) => s + 1)} />
          )}

          {activeNav === "settings" && <SettingsView />}
        </main>
      </div>

      {applyTarget && (
        <ApplyModal
          job={applyTarget.job}
          initialApplication={applyTarget.app || null}
          mode={applyTarget.mode || "apply"}
          onClose={() => {
            setApplyTarget(null);
            setRefreshSignal((s) => s + 1);
          }}
          onUpdated={() => setRefreshSignal((s) => s + 1)}
        />
      )}
    </div>
  );
}
