"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Download, ExternalLink, Loader2, RefreshCw } from "lucide-react";
import { apiRequest, type PaginatedResponse } from "@/lib/api";
import type { ApplicationRecord } from "@/lib/types";
import { StatusBadge } from "./StatusBadge";

interface ApplicationsViewProps {
  onResumeApplication: (app: ApplicationRecord) => void;
  refreshSignal?: number;
}

const APP_STATUSES = [
  "ready_to_apply",
  "ready_to_review",
  "in_progress",
  "waiting_for_info",
  "submitted",
  "submission_uncertain",
  "application_failed",
  "assessment_received",
  "interview_scheduled",
  "rejected",
  "offer_received",
  "withdrawn",
];

export function ApplicationsView({ onResumeApplication, refreshSignal = 0 }: ApplicationsViewProps) {
  const [apps, setApps] = useState<ApplicationRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [statusFilter, setStatusFilter] = useState("");
  const [refreshingExcel, setRefreshingExcel] = useState(false);
  const [notice, setNotice] = useState("");

  const loadApps = useCallback(async () => {
    setLoading(true);
    try {
      const qs = statusFilter ? `?status=${statusFilter}` : "";
      const res = await apiRequest<PaginatedResponse<ApplicationRecord>>(`/applications/${qs}`);
      setApps(res.results || []);
    } finally {
      setLoading(false);
    }
  }, [statusFilter]);

  useEffect(() => {
    loadApps();
  }, [loadApps, refreshSignal]);

  async function handleStatusChange(appId: string, newStatus: string) {
    await apiRequest(`/applications/${appId}/`, {
      method: "PATCH",
      body: JSON.stringify({ status: newStatus }),
    });
    await loadApps();
  }

  async function handleRefreshExcel() {
    setRefreshingExcel(true);
    setNotice("");
    try {
      await apiRequest("/applications/excel/refresh/", { method: "POST" });
      setNotice("Excel workbook refreshed with latest database records.");
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Could not refresh workbook.");
    } finally {
      setRefreshingExcel(false);
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Applications Tracker</h1>
          <p className="text-sm text-slate-500">
            Every application initiated through JobPilot with verification evidence and Excel sync
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button onClick={handleRefreshExcel} disabled={refreshingExcel} className="btn-secondary">
            {refreshingExcel ? <Loader2 className="h-4 w-4 animate-spin" /> : <RefreshCw className="h-4 w-4" />}
            Refresh Excel
          </button>
          <a href="/api/v1/applications/excel/download/" className="btn-primary">
            <Download className="h-4 w-4" />
            Download Workbook (.xlsx)
          </a>
        </div>
      </div>

      {notice && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2 text-sm text-emerald-800">
          {notice}
        </div>
      )}

      <div className="flex items-center gap-2">
        <select
          className="input w-auto"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
        >
          <option value="">All Statuses</option>
          {APP_STATUSES.map((st) => (
            <option key={st} value={st}>
              {st.replace(/_/g, " ")}
            </option>
          ))}
        </select>
      </div>

      <div className="card overflow-x-auto">
        {loading ? (
          <div className="flex justify-center py-12">
            <Loader2 className="h-6 w-6 animate-spin text-slate-400" />
          </div>
        ) : apps.length === 0 ? (
          <div className="p-10 text-center text-sm text-slate-500">
            No applications recorded yet. Click Apply on any discovered job to start the automated workflow.
          </div>
        ) : (
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-100 bg-slate-50/70 text-xs font-medium uppercase text-slate-500 dark:border-slate-800 dark:bg-slate-800/40">
              <tr>
                <th className="px-4 py-3">Position / Company</th>
                <th className="px-4 py-3">Source / Adapter</th>
                <th className="px-4 py-3">Match</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Confirmation</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {apps.map((app) => (
                <tr key={app.id} className="hover:bg-slate-50/50 dark:hover:bg-slate-800/20">
                  <td className="px-4 py-3">
                    <div className="font-medium text-slate-900 dark:text-slate-100">{app.job_title}</div>
                    <div className="text-xs text-slate-500">
                      {app.company_name} · {app.job_location || "Unspecified"}
                    </div>
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-500">
                    <div className="uppercase">{app.job_source}</div>
                    <div>{app.adapter_used || "—"}</div>
                  </td>
                  <td className="px-4 py-3 text-xs font-medium">{Math.round(app.match_score)}%</td>
                  <td className="px-4 py-3">
                    <div className="flex flex-col gap-1">
                      <StatusBadge value={app.status} />
                      <select
                        className="rounded border border-slate-200 bg-transparent px-1 py-0.5 text-[11px] text-slate-500 dark:border-slate-700"
                        value={app.status}
                        onChange={(e) => handleStatusChange(app.id, e.target.value)}
                      >
                        {APP_STATUSES.map((st) => (
                          <option key={st} value={st}>
                            {st.replace(/_/g, " ")}
                          </option>
                        ))}
                      </select>
                    </div>
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-500">
                    {app.confirmation_reference ? (
                      <code className="rounded bg-slate-100 px-1.5 py-0.5 dark:bg-slate-800">
                        {app.confirmation_reference}
                      </code>
                    ) : (
                      app.pause_reason || app.error_message || "—"
                    )}
                  </td>
                  <td className="px-4 py-3 text-right">
                    <div className="inline-flex items-center gap-2">
                      <button
                        onClick={() => onResumeApplication(app)}
                        className="btn-secondary px-2.5 py-1 text-xs"
                      >
                        {app.status === "waiting_for_info" ? "Answer & Resume" : "Details"}
                      </button>
                      <a
                        href={app.job_apply_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="rounded p-1 text-slate-400 hover:text-blue-600"
                      >
                        <ExternalLink className="h-4 w-4" />
                      </a>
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
