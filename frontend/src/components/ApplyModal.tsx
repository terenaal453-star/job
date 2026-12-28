"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ClipboardCopy,
  ExternalLink,
  Globe,
  Loader2,
  Lock,
  Monitor,
  RotateCcw,
  Send,
  ShieldAlert,
  Wifi,
  WifiOff,
  X,
} from "lucide-react";
import { apiRequest, ApiError } from "@/lib/api";
import type { ApplicationRecord, Job } from "@/lib/types";
import { FieldVerificationPanel, type LiveFieldRecord } from "./FieldVerificationPanel";
import { StatusBadge } from "./StatusBadge";

interface LiveState {
  application_id: string;
  status: string;
  step: string;
  stage?: string;
  action_message: string;
  current_url: string;
  page_title?: string;
  progress_pct: number;
  frame_data_uri?: string;
  frame_url?: string;
  frame_seq: number;
  frame_size_bytes?: number;
  event_version?: number;
  fields?: LiveFieldRecord[];
  fields_total?: number;
  fields_completed?: number;
  fields_remaining?: number;
  fields_failed?: number;
  events: Array<{ ts: string; step: string; message: string }>;
}

const STAGE_LABELS: Record<string, string> = {
  initializing_browser: "Initializing browser",
  browser_ready: "Browser ready",
  opening_application: "Opening application",
  page_loaded: "Page loaded",
  detecting_form: "Detecting form",
  filling_information: "Filling information",
  verifying_information: "Verifying information",
  uploading_resume: "Uploading resume",
  awaiting_manual_input: "Awaiting manual input",
  awaiting_review: "Awaiting review",
  ready_for_submission: "Ready for submission",
  completed: "Completed",
  failed: "Failed",
  manual_intervention_required: "Manual intervention required",
};

const TERMINAL_APP_STATUSES = new Set([
  "submitted",
  "submission_uncertain",
  "application_failed",
  "ready_to_apply",
  "ready_to_review",
  "waiting_for_info",
]);

interface ApplyModalProps {
  job: Job;
  initialApplication?: ApplicationRecord | null;
  mode?: "apply" | "preview" | "submit";
  onClose: () => void;
  onUpdated: (app: ApplicationRecord) => void;
}

export function ApplyModal({
  job,
  initialApplication = null,
  mode = "preview",
  onClose,
  onUpdated,
}: ApplyModalProps) {
  const [app, setApp] = useState<ApplicationRecord | null>(initialApplication);
  const [live, setLive] = useState<LiveState | null>(null);
  const [frameSrc, setFrameSrc] = useState<string>("");
  const [streamMode, setStreamMode] = useState<"sse" | "polling" | "idle">("idle");
  const [loading, setLoading] = useState(!initialApplication);
  const [submitting, setSubmitting] = useState(false);
  const [showBrowser, setShowBrowser] = useState(true);
  const [error, setError] = useState("");
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [previewEdits, setPreviewEdits] = useState<Record<string, string>>({});
  const [saveFlags, setSaveFlags] = useState<Record<string, boolean>>({});
  const [copiedKey, setCopiedKey] = useState("");

  const esRef = useRef<EventSource | null>(null);
  const pollTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const pollInFlightRef = useRef(false);
  const lastSeqRef = useRef(0);
  const mountedRef = useRef(true);

  const stopStreams = useCallback(() => {
    if (esRef.current) {
      esRef.current.close();
      esRef.current = null;
    }
    if (pollTimerRef.current) {
      clearTimeout(pollTimerRef.current);
      pollTimerRef.current = null;
    }
    pollInFlightRef.current = false;
    setStreamMode("idle");
  }, []);

  const initFormState = useCallback((record: ApplicationRecord) => {
    const initial: Record<string, string> = {};
    const flags: Record<string, boolean> = {};
    for (const q of record.missing_questions || []) {
      initial[q.field_key] = q.suggested_answer || "";
      flags[q.field_key] = !q.is_sensitive;
    }
    setAnswers(initial);
    setSaveFlags(flags);
    const edits: Record<string, string> = {};
    for (const ans of record.answers || []) {
      if (ans.field_type !== "file") {
        edits[ans.field_key] = ans.answer_text;
      }
    }
    setPreviewEdits(edits);
  }, []);

  const applyLiveUpdate = useCallback((nextLive: LiveState) => {
    if (!nextLive) return;
    setLive(nextLive);
    if (nextLive.frame_seq && nextLive.frame_seq !== lastSeqRef.current) {
      lastSeqRef.current = nextLive.frame_seq;
      if (nextLive.frame_url) {
        setFrameSrc(nextLive.frame_url);
      } else if (nextLive.frame_data_uri) {
        setFrameSrc(nextLive.frame_data_uri);
      }
    } else if (!frameSrc && nextLive.frame_data_uri) {
      setFrameSrc(nextLive.frame_data_uri);
    }
  }, [frameSrc]);

  const fetchFinalApplication = useCallback(
    async (appId: string) => {
      try {
        const res = await apiRequest<{ live: LiveState; application: ApplicationRecord }>(
          `/applications/${appId}/live/?include_frame=0`
        );
        if (!mountedRef.current) return;
        if (res.live) applyLiveUpdate(res.live);
        if (res.application) {
          setApp(res.application);
          initFormState(res.application);
          onUpdated(res.application);
        }
      } catch {
        // ignore transient refresh failure
      }
    },
    [applyLiveUpdate, initFormState, onUpdated]
  );

  const startPollingFallback = useCallback(
    (appId: string) => {
      if (pollTimerRef.current || !mountedRef.current) return;
      setStreamMode("polling");

      const tick = async () => {
        if (!mountedRef.current || pollInFlightRef.current) return;
        pollInFlightRef.current = true;
        try {
          const res = await apiRequest<{ live: LiveState; application: ApplicationRecord }>(
            `/applications/${appId}/live/?since_seq=${lastSeqRef.current}&include_frame=0`,
            { timeoutMs: 10000 }
          );
          if (!mountedRef.current) return;
          if (res.live) applyLiveUpdate(res.live);
          if (res.application) {
            setApp(res.application);
            if (TERMINAL_APP_STATUSES.has(res.application.status)) {
              initFormState(res.application);
              onUpdated(res.application);
              stopStreams();
              return;
            }
          }
        } catch {
          // retry smoothly on next tick
        } finally {
          pollInFlightRef.current = false;
        }
        if (mountedRef.current) {
          pollTimerRef.current = setTimeout(tick, 1200);
        }
      };
      tick();
    },
    [applyLiveUpdate, initFormState, onUpdated, stopStreams]
  );

  const startLiveStream = useCallback(
    (appId: string) => {
      stopStreams();
      if (typeof EventSource === "undefined") {
        startPollingFallback(appId);
        return;
      }
      setStreamMode("sse");
      const es = new EventSource(`/api/v1/applications/${appId}/live/events/`, {
        withCredentials: true,
      });
      esRef.current = es;

      const handlePayload = (ev: MessageEvent) => {
        if (!mountedRef.current) return;
        try {
          const data = JSON.parse(ev.data) as LiveState;
          applyLiveUpdate(data);
          if (data.status && TERMINAL_APP_STATUSES.has(data.status)) {
            fetchFinalApplication(appId);
            stopStreams();
          }
        } catch {
          // ignore malformed heartbeat
        }
      };

      es.addEventListener("snapshot", handlePayload);
      es.addEventListener("update", handlePayload);
      es.addEventListener("done", () => {
        if (!mountedRef.current) return;
        fetchFinalApplication(appId);
        stopStreams();
      });
      es.onerror = () => {
        if (esRef.current) {
          esRef.current.close();
          esRef.current = null;
        }
        if (mountedRef.current) {
          startPollingFallback(appId);
        }
      };
    },
    [applyLiveUpdate, fetchFinalApplication, startPollingFallback, stopStreams]
  );

  async function startApply(runMode: "apply" | "preview" | "submit" = mode) {
    setLoading(true);
    setError("");
    lastSeqRef.current = 0;
    setFrameSrc("");
    stopStreams();
    try {
      // Clicking Apply always runs in Preview/Review mode unless explicit Submit is requested
      const effectiveMode = runMode === "submit" ? "submit" : "preview";
      const res = await apiRequest<ApplicationRecord>("/applications/apply/", {
        method: "POST",
        body: JSON.stringify({ job_id: job.id, async_mode: true, mode: effectiveMode }),
      });
      setApp(res);
      initFormState(res);
      onUpdated(res);
      if (res.status === "in_progress") {
        startLiveStream(res.id);
      } else {
        await fetchFinalApplication(res.id);
      }
    } catch (err) {
      if (err instanceof ApiError && err.status === 409 && err.data) {
        const existing = err.data as ApplicationRecord;
        setApp(existing);
        setError("You have already submitted an application for this role (duplicate prevented).");
      } else {
        setError(err instanceof Error ? err.message : "Failed to start application.");
      }
    } finally {
      setLoading(false);
    }
  }

  async function handleConfirmFinalSubmit() {
    if (!app) return;
    setSubmitting(true);
    setError("");
    try {
      const res = await apiRequest<ApplicationRecord>(`/applications/${app.id}/confirm-submit/`, {
        method: "POST",
        body: JSON.stringify({ edited_answers: previewEdits }),
      });
      setApp(res);
      initFormState(res);
      onUpdated(res);
      if (res.status === "in_progress") {
        startLiveStream(res.id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not submit application.");
    } finally {
      setSubmitting(false);
    }
  }

  useEffect(() => {
    mountedRef.current = true;
    if (initialApplication) {
      initFormState(initialApplication);
      fetchFinalApplication(initialApplication.id).then(() => {
        if (initialApplication.status === "in_progress") {
          startLiveStream(initialApplication.id);
        }
      });
    } else {
      startApply(mode);
    }
    return () => {
      mountedRef.current = false;
      stopStreams();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [job.id]);

  async function handleSubmitAnswers(e: React.FormEvent) {
    e.preventDefault();
    if (!app) return;
    setSubmitting(true);
    setError("");
    try {
      const payload = (app.missing_questions || []).map((q) => ({
        field_key: q.field_key,
        question: q.question,
        answer: answers[q.field_key] || "",
        category: q.category,
        save_to_memory: saveFlags[q.field_key] ?? true,
        reuse_permission: q.is_sensitive ? "ask_each_time" : "always",
      }));
      const res = await apiRequest<ApplicationRecord>(
        `/applications/${app.id}/submit-answers/`,
        {
          method: "POST",
          body: JSON.stringify({ answers: payload }),
        }
      );
      setApp(res);
      initFormState(res);
      onUpdated(res);
      if (res.status === "in_progress") {
        startLiveStream(res.id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not submit answers.");
    } finally {
      setSubmitting(false);
    }
  }

  function copyText(key: string, text: string) {
    navigator.clipboard.writeText(text);
    setCopiedKey(key);
    setTimeout(() => setCopiedKey(""), 1500);
  }

  const isRunning = loading || app?.status === "in_progress";
  const displayUrl = live?.current_url || job.apply_url;
  const stageLabel = (live?.stage && STAGE_LABELS[live.stage]) || live?.stage || "";
  const pct = live?.progress_pct ?? (isRunning ? 8 : 100);
  const frameKb = live?.frame_size_bytes ? `${Math.round(live.frame_size_bytes / 1024)} KB` : "";

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4 backdrop-blur-sm">
      <div className="card max-h-[92vh] w-full max-w-4xl overflow-y-auto p-6">
        <div className="flex items-start justify-between gap-4 border-b border-slate-100 pb-4 dark:border-slate-800">
          <div className="min-w-0">
            <h2 className="truncate text-lg font-semibold text-slate-900 dark:text-slate-100">
              {job.title}
            </h2>
            <p className="text-sm text-slate-500">
              {job.company_name} · {job.location || "Remote / Unspecified"} ·{" "}
              <span className="uppercase">{job.ats_platform || job.source_code}</span>
              {live?.page_title && (
                <span className="ml-2 text-xs text-slate-400">({live.page_title})</span>
              )}
            </p>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setShowBrowser((v) => !v)}
              className="btn-secondary px-2.5 py-1.5 text-xs"
              title="Toggle live browser window"
            >
              <Monitor className="h-3.5 w-3.5" />
              {showBrowser ? "Hide Preview" : "Show Preview"}
            </button>
            <button
              onClick={onClose}
              className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700 dark:hover:bg-slate-800"
              aria-label="Close"
            >
              <X className="h-5 w-5" />
            </button>
          </div>
        </div>

        {/* Live Visual Mini Browser Window */}
        {showBrowser && (
          <div className="mt-4 overflow-hidden rounded-xl border border-slate-300 bg-slate-900 shadow-lg dark:border-slate-700">
            <div className="flex items-center gap-3 border-b border-slate-700 bg-slate-800 px-3 py-2">
              <div className="flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-full bg-rose-500/80" />
                <span className="h-2.5 w-2.5 rounded-full bg-amber-400/80" />
                <span className="h-2.5 w-2.5 rounded-full bg-emerald-400/80" />
              </div>
              <div className="flex min-w-0 flex-1 items-center gap-1.5 rounded-md bg-slate-900/90 px-2.5 py-1 text-[11px] text-slate-300">
                <Lock className="h-3 w-3 shrink-0 text-emerald-400" />
                <span className="truncate font-mono">{displayUrl}</span>
              </div>
              <div className="flex shrink-0 items-center gap-2 text-[11px] text-slate-300">
                {streamMode === "sse" && isRunning && (
                  <span className="inline-flex items-center gap-1 text-emerald-400" title="Live Server-Sent Events stream">
                    <Wifi className="h-3 w-3" /> Live
                  </span>
                )}
                {streamMode === "polling" && isRunning && (
                  <span className="inline-flex items-center gap-1 text-amber-300" title="Polling fallback active">
                    <WifiOff className="h-3 w-3" /> Poll
                  </span>
                )}
                {frameKb && (
                  <span className="hidden rounded bg-slate-700/80 px-1.5 py-0.5 font-mono text-[10px] sm:inline">
                    {frameKb}
                  </span>
                )}
                <span className="rounded bg-slate-700 px-1.5 py-0.5 font-mono text-[10px]">
                  {pct}%
                </span>
              </div>
            </div>

            <div className="h-1 w-full bg-slate-800">
              <div
                className={`h-full transition-all duration-300 ${
                  app?.status === "application_failed"
                    ? "bg-rose-500"
                    : app?.status === "submitted"
                      ? "bg-emerald-500"
                      : "bg-sky-500"
                }`}
                style={{ width: `${Math.max(4, pct)}%` }}
              />
            </div>

            <div className="relative flex min-h-[240px] max-h-[340px] items-center justify-center overflow-hidden bg-slate-950">
              {frameSrc ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  src={frameSrc}
                  alt="Live application browser preview"
                  className="h-full max-h-[340px] w-full bg-white object-contain"
                />
              ) : (
                <div className="flex flex-col items-center gap-2.5 p-8 text-center text-slate-400">
                  {isRunning ? (
                    <Loader2 className="h-7 w-7 animate-spin text-sky-400" />
                  ) : (
                    <Globe className="h-7 w-7 text-slate-500" />
                  )}
                  <div className="text-xs font-medium text-slate-200">
                    {stageLabel ? `${stageLabel}: ` : ""}
                    {live?.action_message ||
                      (isRunning
                        ? "Launching Chromium browser and loading application page..."
                        : app?.status === "ready_to_apply"
                          ? "This portal requires manual login/CAPTCHA — prepared answers are ready below."
                          : "No browser screenshot captured for this run yet.")}
                  </div>
                </div>
              )}
            </div>

            <div className="flex items-center justify-between gap-3 border-t border-slate-700 bg-slate-800/90 px-3 py-1.5 text-[11px] text-slate-300">
              <div className="flex min-w-0 items-center gap-2">
                {isRunning && <Loader2 className="h-3 w-3 shrink-0 animate-spin text-sky-400" />}
                {stageLabel && (
                  <span className="shrink-0 rounded bg-slate-700 px-1.5 py-0.5 text-[10px] font-medium text-sky-300">
                    {stageLabel}
                  </span>
                )}
                <span className="truncate">{live?.action_message || "Ready"}</span>
              </div>
              <a
                href={displayUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex shrink-0 items-center gap-1 text-sky-400 hover:underline"
              >
                Open Tab <ExternalLink className="h-3 w-3" />
              </a>
            </div>
          </div>
        )}

        {/* Dedicated Real-Time Field Verification Panel */}
        {(live?.fields && live.fields.length > 0) && (
          <div className="mt-4">
            <FieldVerificationPanel
              fields={live.fields}
              total={live.fields_total ?? live.fields.length}
              completed={live.fields_completed ?? 0}
              remaining={live.fields_remaining ?? 0}
              failed={live.fields_failed ?? 0}
            />
          </div>
        )}

        {error && (
          <div className="mt-4 flex items-start justify-between gap-3 rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700 dark:border-rose-900 dark:bg-rose-950/50 dark:text-rose-300">
            <div className="flex items-start gap-2">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{error}</span>
            </div>
            {app?.status !== "submitted" && (
              <button onClick={() => startApply("preview")} className="btn-secondary shrink-0 px-2.5 py-1 text-xs">
                <RotateCcw className="h-3.5 w-3.5" /> Retry
              </button>
            )}
          </div>
        )}

        {app && (
          <div className="mt-5 space-y-5">
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg bg-slate-50 px-4 py-2.5 dark:bg-slate-800/50">
              <div className="flex items-center gap-2">
                <span className="text-xs font-medium text-slate-500">Status:</span>
                <StatusBadge value={app.status} />
                {app.adapter_used && (
                  <span className="text-xs text-slate-500">
                    via <code>{app.adapter_used}</code>
                  </span>
                )}
              </div>
              <div className="flex items-center gap-3">
                {(app.status === "application_failed" || app.status === "submission_uncertain") && (
                  <button onClick={() => startApply("preview")} className="btn-secondary px-2.5 py-1 text-xs">
                    <RotateCcw className="h-3.5 w-3.5" /> Re-run Preview
                  </button>
                )}
                <a
                  href={job.apply_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1 text-xs font-medium text-blue-600 hover:underline"
                >
                  Open Official Posting <ExternalLink className="h-3.5 w-3.5" />
                </a>
              </div>
            </div>

            {app.status === "ready_to_review" && (
              <div className="space-y-3 rounded-xl border border-violet-200 bg-violet-50/70 p-4 dark:border-violet-900 dark:bg-violet-950/30">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h3 className="text-sm font-semibold text-violet-900 dark:text-violet-200">
                      Review Before Submitting ({(app.answers || []).length} verified field{(app.answers || []).length === 1 ? "" : "s"})
                    </h3>
                    <p className="text-xs text-violet-700 dark:text-violet-300">
                      Nothing has been submitted yet. Review or edit any field below, then explicitly click <strong>Submit Application</strong>.
                    </p>
                  </div>
                </div>
                <div className="max-h-60 space-y-2 overflow-y-auto pr-1">
                  {(app.answers || []).map((ans) => (
                    <div key={ans.id} className="rounded-lg border border-slate-200 bg-white p-2.5 text-xs dark:border-slate-700 dark:bg-slate-900">
                      <div className="mb-1 flex items-center justify-between gap-2">
                        <span className="font-medium text-slate-700 dark:text-slate-200">
                          {ans.question_text || ans.field_key}
                        </span>
                        <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] text-slate-500 dark:bg-slate-800">
                          {ans.source}
                        </span>
                      </div>
                      {ans.field_type === "file" ? (
                        <div className="font-mono text-emerald-700 dark:text-emerald-400">
                          Attached &amp; verified: {ans.answer_text}
                        </div>
                      ) : (
                        <input
                          className="input py-1 text-xs"
                          value={previewEdits[ans.field_key] ?? ans.answer_text}
                          onChange={(e) =>
                            setPreviewEdits({ ...previewEdits, [ans.field_key]: e.target.value })
                          }
                        />
                      )}
                    </div>
                  ))}
                </div>
                <div className="flex flex-wrap justify-end gap-2 pt-1">
                  <button
                    type="button"
                    onClick={() => startApply("preview")}
                    className="btn-secondary text-xs"
                  >
                    Re-run Preview
                  </button>
                  <button
                    type="button"
                    disabled={submitting}
                    onClick={handleConfirmFinalSubmit}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-4 py-2 text-sm font-medium text-white transition hover:bg-emerald-700 disabled:opacity-50"
                  >
                    {submitting ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
                    Submit Application
                  </button>
                </div>
              </div>
            )}

            {app.status === "submitted" && (
              <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-emerald-900 dark:border-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-200">
                <div className="flex items-center gap-2 font-semibold">
                  <CheckCircle2 className="h-5 w-5 text-emerald-600" />
                  Application Submitted &amp; Verified
                </div>
                {app.confirmation_reference && (
                  <p className="mt-2 text-sm">
                    Confirmation Reference:{" "}
                    <code className="rounded bg-white/70 px-1.5 py-0.5 font-mono text-xs dark:bg-slate-900">
                      {app.confirmation_reference}
                    </code>
                  </p>
                )}
                {typeof app.submission_evidence?.confirmation_excerpt === "string" && (
                  <p className="mt-2 text-xs text-emerald-800 dark:text-emerald-300">
                    Evidence: {app.submission_evidence.confirmation_excerpt}
                  </p>
                )}
                <p className="mt-2 text-xs text-emerald-700 dark:text-emerald-400">
                  Your Application Tracker and 5-sheet Excel workbook have been updated automatically.
                </p>
              </div>
            )}

            {app.status === "waiting_for_info" && (
              <form onSubmit={handleSubmitAnswers} className="space-y-4">
                <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-300">
                  JobPilot filled all known fields and paused only for the missing or sensitive questions below. Confirm your answers to save them to Candidate Memory and resume automatically.
                </div>
                {(app.missing_questions || []).map((q) => (
                  <div key={q.field_key} className="rounded-lg border border-slate-200 p-3.5 dark:border-slate-700">
                    <label className="mb-1.5 flex items-center justify-between gap-2 text-sm font-medium">
                      <span>
                        {q.question}
                        {q.required && <span className="ml-1 text-rose-500">*</span>}
                      </span>
                      {q.is_sensitive && (
                        <span className="inline-flex items-center gap-1 rounded bg-amber-100 px-1.5 py-0.5 text-[11px] font-medium text-amber-800">
                          <ShieldAlert className="h-3 w-3" /> Sensitive
                        </span>
                      )}
                    </label>

                    {q.field_type === "select" && q.options.length > 0 ? (
                      <select
                        className="input"
                        required={q.required}
                        value={answers[q.field_key] || ""}
                        onChange={(e) => setAnswers({ ...answers, [q.field_key]: e.target.value })}
                      >
                        <option value="">-- Select option --</option>
                        {q.options.map((opt) => (
                          <option key={opt} value={opt}>
                            {opt}
                          </option>
                        ))}
                      </select>
                    ) : q.field_type === "radio" && q.options.length > 0 ? (
                      <div className="flex flex-wrap gap-3 pt-1">
                        {q.options.map((opt) => (
                          <label key={opt} className="inline-flex items-center gap-2 text-sm">
                            <input
                              type="radio"
                              name={q.field_key}
                              value={opt}
                              required={q.required}
                              checked={(answers[q.field_key] || "") === opt}
                              onChange={() => setAnswers({ ...answers, [q.field_key]: opt })}
                            />
                            {opt}
                          </label>
                        ))}
                      </div>
                    ) : q.field_type === "checkbox" ? (
                      <label className="inline-flex items-center gap-2 pt-1 text-sm">
                        <input
                          type="checkbox"
                          checked={(answers[q.field_key] || "").toLowerCase() === "yes"}
                          onChange={(e) =>
                            setAnswers({
                              ...answers,
                              [q.field_key]: e.target.checked ? "Yes" : "No",
                            })
                          }
                        />
                        Yes / I confirm
                      </label>
                    ) : q.field_type === "textarea" ? (
                      <textarea
                        className="input min-h-[80px]"
                        required={q.required}
                        value={answers[q.field_key] || ""}
                        onChange={(e) => setAnswers({ ...answers, [q.field_key]: e.target.value })}
                      />
                    ) : (
                      <input
                        className="input"
                        type={q.field_type === "date" ? "date" : "text"}
                        required={q.required}
                        value={answers[q.field_key] || ""}
                        onChange={(e) => setAnswers({ ...answers, [q.field_key]: e.target.value })}
                      />
                    )}

                    <label className="mt-2 inline-flex items-center gap-2 text-xs text-slate-500">
                      <input
                        type="checkbox"
                        checked={saveFlags[q.field_key] ?? true}
                        onChange={(e) =>
                          setSaveFlags({ ...saveFlags, [q.field_key]: e.target.checked })
                        }
                      />
                      Remember this verified answer in Candidate Memory
                      {q.is_sensitive ? " (will still ask confirmation before reuse)" : ""}
                    </label>
                  </div>
                ))}

                <div className="flex justify-end gap-2">
                  <button type="button" onClick={onClose} className="btn-secondary">
                    Pause for Later
                  </button>
                  <button type="submit" disabled={submitting} className="btn-accent">
                    {submitting && <Loader2 className="h-4 w-4 animate-spin" />}
                    Save Answers &amp; Resume Preview
                  </button>
                </div>
              </form>
            )}

            {app.status === "ready_to_apply" && app.handoff_payload?.prepared_answers && (
              <div className="space-y-3">
                <div className="rounded-lg border border-blue-200 bg-blue-50 p-3 text-sm text-blue-800 dark:border-blue-900 dark:bg-blue-950/40 dark:text-blue-200">
                  <p className="font-medium">Prepared Manual Handoff</p>
                  <p className="mt-1 text-xs">
                    {app.error_message ||
                      app.handoff_payload.reason ||
                      "This portal requires interactive login/CAPTCHA or manual submission."}
                  </p>
                </div>
                <div className="space-y-2">
                  <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                    Verified Answers Ready to Copy
                  </p>
                  {app.handoff_payload.prepared_answers.map((item, idx) => {
                    const valStr =
                      typeof item.answer === "string"
                        ? item.answer
                        : JSON.stringify(item.answer);
                    return (
                      <div
                        key={idx}
                        className="flex items-center justify-between gap-2 rounded-lg border border-slate-200 px-3 py-2 text-xs dark:border-slate-700"
                      >
                        <div className="min-w-0">
                          <span className="font-medium text-slate-700 dark:text-slate-200">
                            {item.question}:
                          </span>{" "}
                          <span className="truncate text-slate-500">{valStr}</span>
                        </div>
                        <button
                          type="button"
                          onClick={() => copyText(String(idx), valStr)}
                          className="shrink-0 rounded p-1 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
                          title="Copy answer"
                        >
                          <ClipboardCopy className="h-3.5 w-3.5" />
                        </button>
                        {copiedKey === String(idx) && (
                          <span className="text-[11px] text-emerald-600">Copied</span>
                        )}
                      </div>
                    );
                  })}
                </div>
                <div className="flex justify-end gap-2">
                  <a
                    href={app.handoff_payload.apply_url || job.apply_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="btn-accent"
                  >
                    Open Official Application Page <ExternalLink className="h-4 w-4" />
                  </a>
                </div>
              </div>
            )}

            {app.status === "application_failed" && app.error_message && !error && (
              <div className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-700 dark:border-rose-900 dark:bg-rose-950/40 dark:text-rose-300">
                {app.error_message}
              </div>
            )}

            {app.status === "submission_uncertain" && (
              <div className="rounded-lg border border-orange-200 bg-orange-50 p-3 text-sm text-orange-800">
                Submit was clicked, but the confirmation message was ambiguous. Do not retry blindly — review the screenshot above or open the official page before marking it submitted.
              </div>
            )}

            {((live?.events && live.events.length > 0) || (app.logs && app.logs.length > 0)) && (
              <div className="border-t border-slate-100 pt-3 dark:border-slate-800">
                <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-400">
                  Real-Time Activity Log
                </p>
                <div className="max-h-40 space-y-1 overflow-y-auto rounded-lg bg-slate-50 p-2.5 font-mono text-[11px] text-slate-600 dark:bg-slate-950 dark:text-slate-400">
                  {live?.events && live.events.length > 0
                    ? live.events.map((ev, i) => (
                        <div key={i}>
                          <span className="text-slate-400">{ev.ts} — </span>
                          <span>{ev.message}</span>
                        </div>
                      ))
                    : (app.logs || []).map((l) => (
                        <div key={l.id}>
                          <span className="text-slate-400">[{l.step}]</span> {l.message}
                        </div>
                      ))}
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
