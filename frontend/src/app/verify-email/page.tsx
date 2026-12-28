"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Briefcase, CheckCircle2, Loader2, XCircle } from "lucide-react";
import { apiRequest } from "@/lib/api";

function VerifyEmailContent() {
  const params = useSearchParams();
  const initialToken = params.get("token") || "";

  const [token, setToken] = useState(initialToken);
  const [resendEmail, setResendEmail] = useState("");
  const [status, setStatus] = useState<"idle" | "verifying" | "verified" | "error">("idle");
  const [message, setMessage] = useState("");
  const [resendMsg, setResendMsg] = useState("");

  async function verifyToken(tok: string) {
    setStatus("verifying");
    setMessage("");
    try {
      const res = await apiRequest<{ detail: string }>("/auth/verify-email/", {
        method: "POST",
        body: JSON.stringify({ token: tok.trim() }),
      });
      setStatus("verified");
      setMessage(res.detail);
    } catch (err) {
      setStatus("error");
      setMessage(err instanceof Error ? err.message : "Verification link is invalid or expired.");
    }
  }

  useEffect(() => {
    if (initialToken) {
      verifyToken(initialToken);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initialToken]);

  async function handleResend(e: React.FormEvent) {
    e.preventDefault();
    setResendMsg("");
    try {
      const res = await apiRequest<{ detail: string }>("/auth/resend-verification/", {
        method: "POST",
        body: JSON.stringify({ email: resendEmail.trim().toLowerCase() }),
      });
      setResendMsg(res.detail);
    } catch (err) {
      setResendMsg(err instanceof Error ? err.message : "Could not send link.");
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 px-4 py-12 dark:bg-slate-950">
      <div className="w-full max-w-md space-y-6">
        <div className="flex flex-col items-center text-center">
          <div className="mb-3 flex h-11 w-11 items-center justify-center rounded-xl bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900">
            <Briefcase className="h-5 w-5" />
          </div>
          <h1 className="text-2xl font-semibold tracking-tight">Verify your email</h1>
        </div>

        <div className="card space-y-5 p-6">
          {status === "verifying" && (
            <div className="flex items-center justify-center gap-2 py-4 text-sm text-slate-500">
              <Loader2 className="h-4 w-4 animate-spin" /> Verifying token...
            </div>
          )}

          {status === "verified" && (
            <div className="space-y-4 text-center">
              <CheckCircle2 className="mx-auto h-10 w-10 text-emerald-600" />
              <p className="text-sm text-slate-600 dark:text-slate-400">{message}</p>
              <Link href="/signin" className="btn-primary inline-flex">Continue to Sign In</Link>
            </div>
          )}

          {status === "error" && (
            <div className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2.5 text-sm text-red-700">
              <XCircle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{message}</span>
            </div>
          )}

          {status !== "verified" && (
            <>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  verifyToken(token);
                }}
                className="space-y-3"
              >
                <label className="label" htmlFor="ve-token">Verification token</label>
                <input
                  id="ve-token"
                  type="text"
                  required
                  className="input font-mono text-xs"
                  placeholder="Paste verification token"
                  value={token}
                  onChange={(e) => setToken(e.target.value)}
                />
                <button type="submit" className="btn-primary w-full justify-center">
                  Verify Email
                </button>
              </form>

              <form onSubmit={handleResend} className="space-y-3 border-t border-slate-100 pt-4 dark:border-slate-800">
                <label className="label" htmlFor="ve-resend">Need a new link?</label>
                <div className="flex gap-2">
                  <input
                    id="ve-resend"
                    type="email"
                    required
                    className="input"
                    placeholder="you@example.com"
                    value={resendEmail}
                    onChange={(e) => setResendEmail(e.target.value)}
                  />
                  <button type="submit" className="btn-secondary shrink-0">Resend</button>
                </div>
                {resendMsg && <p className="text-xs text-slate-500">{resendMsg}</p>}
              </form>
            </>
          )}

          <div className="text-center text-xs text-slate-500">
            <Link href="/signin" className="hover:underline">Back to Sign In</Link>
          </div>
        </div>
      </div>
    </div>
  );
}

export default function VerifyEmailPage() {
  return (
    <Suspense fallback={<div className="flex min-h-screen items-center justify-center"><Loader2 className="h-5 w-5 animate-spin text-slate-400" /></div>}>
      <VerifyEmailContent />
    </Suspense>
  );
}
