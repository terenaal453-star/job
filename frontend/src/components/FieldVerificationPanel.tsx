"use client";

import React from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  HelpCircle,
  Loader2,
  MinusCircle,
  XCircle,
} from "lucide-react";

export interface LiveFieldRecord {
  field_key: string;
  label: string;
  field_type: string;
  expected_value: string;
  actual_value: string;
  status: string;
  reason: string;
  source: string;
  required: boolean;
  updated_at: string;
}

interface FieldVerificationPanelProps {
  fields: LiveFieldRecord[];
  total: number;
  completed: number;
  remaining: number;
  failed: number;
}

const STATUS_META: Record<
  string,
  { label: string; cls: string; icon: React.ComponentType<{ className?: string }> }
> = {
  pending: {
    label: "Pending",
    cls: "bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300",
    icon: Clock,
  },
  detecting: {
    label: "Detecting",
    cls: "bg-sky-100 text-sky-700 dark:bg-sky-950/60 dark:text-sky-300",
    icon: Loader2,
  },
  filling: {
    label: "Filling",
    cls: "bg-blue-100 text-blue-700 dark:bg-blue-950/60 dark:text-blue-300",
    icon: Loader2,
  },
  verifying: {
    label: "Verifying",
    cls: "bg-indigo-100 text-indigo-700 dark:bg-indigo-950/60 dark:text-indigo-300",
    icon: Loader2,
  },
  verified: {
    label: "Verified",
    cls: "bg-emerald-100 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300",
    icon: CheckCircle2,
  },
  needs_attention: {
    label: "Needs Attention",
    cls: "bg-amber-100 text-amber-800 dark:bg-amber-950/60 dark:text-amber-300",
    icon: AlertTriangle,
  },
  failed: {
    label: "Failed",
    cls: "bg-rose-100 text-rose-700 dark:bg-rose-950/60 dark:text-rose-300",
    icon: XCircle,
  },
  manual_input_required: {
    label: "Manual Input Required",
    cls: "bg-amber-100 text-amber-800 dark:bg-amber-950/60 dark:text-amber-300",
    icon: HelpCircle,
  },
  skipped: {
    label: "Skipped",
    cls: "bg-slate-100 text-slate-500 dark:bg-slate-800/70 dark:text-slate-400",
    icon: MinusCircle,
  },
};

export const FieldVerificationPanel = React.memo(function FieldVerificationPanel({
  fields,
  total,
  completed,
  remaining,
  failed,
}: FieldVerificationPanelProps) {
  if (!fields || fields.length === 0) {
    return null;
  }

  return (
    <div className="space-y-2.5 rounded-xl border border-slate-200 bg-white p-3.5 dark:border-slate-800 dark:bg-slate-900">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">
          Live Field Verification
        </div>
        <div className="flex flex-wrap items-center gap-2 text-[11px] font-medium">
          <span className="rounded-full bg-slate-100 px-2 py-0.5 text-slate-700 dark:bg-slate-800 dark:text-slate-300">
            Total: {total}
          </span>
          <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300">
            Verified: {completed}
          </span>
          <span className="rounded-full bg-sky-100 px-2 py-0.5 text-sky-700 dark:bg-sky-950/60 dark:text-sky-300">
            Remaining: {remaining}
          </span>
          {failed > 0 && (
            <span className="rounded-full bg-rose-100 px-2 py-0.5 text-rose-700 dark:bg-rose-950/60 dark:text-rose-300">
              Attention: {failed}
            </span>
          )}
        </div>
      </div>

      <div className="max-h-56 divide-y divide-slate-100 overflow-y-auto rounded-lg border border-slate-100 dark:divide-slate-800 dark:border-slate-800">
        {fields.map((f) => {
          const meta = STATUS_META[f.status] || STATUS_META.pending;
          const Icon = meta.icon;
          const spinning =
            f.status === "detecting" || f.status === "filling" || f.status === "verifying";
          return (
            <div
              key={f.field_key}
              className="flex flex-col gap-1 px-3 py-2 text-xs sm:flex-row sm:items-center sm:justify-between"
            >
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-1.5 font-medium text-slate-800 dark:text-slate-200">
                  <span className="truncate">{f.label}</span>
                  {f.required && <span className="text-rose-500">*</span>}
                  <span className="rounded bg-slate-100 px-1 py-0.5 text-[10px] font-normal text-slate-500 dark:bg-slate-800">
                    {f.field_type}
                  </span>
                </div>
                {(f.expected_value || f.actual_value) && (
                  <div className="mt-0.5 truncate text-[11px] text-slate-500">
                    {f.expected_value && (
                      <span>
                        Expected: <span className="font-mono text-slate-700 dark:text-slate-300">{f.expected_value}</span>
                      </span>
                    )}
                    {f.expected_value && f.actual_value && <span className="mx-1.5">·</span>}
                    {f.actual_value && (
                      <span>
                        Browser: <span className="font-mono text-slate-700 dark:text-slate-300">{f.actual_value}</span>
                      </span>
                    )}
                  </div>
                )}
                {f.reason && f.status !== "verified" && (
                  <div className="mt-0.5 text-[11px] text-amber-700 dark:text-amber-400">
                    {f.reason}
                  </div>
                )}
              </div>
              <div className="flex shrink-0 items-center gap-2">
                <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-semibold ${meta.cls}`}>
                  <Icon className={`h-3 w-3 ${spinning ? "animate-spin" : ""}`} />
                  {meta.label}
                </span>
                <span className="font-mono text-[10px] text-slate-400">{f.updated_at}</span>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
});
