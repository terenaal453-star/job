"use client";

import React, { Suspense, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Briefcase, CheckCircle2, Loader2 } from "lucide-react";
import { apiRequest } from "@/lib/api";

function ResetPasswordForm() {
  const params = useSearchParams();
  const [token, setToken] = useState(params.get("token") || "");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    if (password !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }
    setSubmitting(true);
    try {
      await apiRequest("/auth/reset-password/", {
        method: "POST",
        body: JSON.stringify({
          token: token.trim(),
          password,
          confirm_password: confirmPassword,
        }),
      });
      setDone(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Password reset failed.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 px-4 py-12 dark:bg-slate-950">
      <div className="w-full max-w-md space-y-6">
        <div className="flex flex-col items-center text-center">
          <div className="mb-3 flex h-11 w-11 items-center justify-center rounded-xl bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900">
            <Briefcase className="h-5 w-5" />
          </div>
          <h1 className="text-2xl font-semibold tracking-tight">Reset password</h1>
          <p className="mt-1 text-sm text-slate-500">Choose a strong new password (10+ characters)</p>
        </div>

        <div className="card p-6">
          {done ? (
            <div className="space-y-4 text-center">
              <CheckCircle2 className="mx-auto h-10 w-10 text-emerald-600" />
              <p className="text-sm text-slate-600 dark:text-slate-400">
                Your password has been updated and all prior sessions have been signed out.
              </p>
              <Link href="/signin" className="btn-primary inline-flex">Sign In</Link>
            </div>
          ) : (
            <form onSubmit={handleSubmit} className="space-y-4">
              {error && (
                <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
                  {error}
                </div>
              )}
              {!params.get("token") && (
                <div>
                  <label className="label" htmlFor="rp-token">Reset token</label>
                  <input
                    id="rp-token"
                    type="text"
                    required
                    className="input font-mono text-xs"
                    value={token}
                    onChange={(e) => setToken(e.target.value)}
                  />
                </div>
              )}
              <div>
                <label className="label" htmlFor="rp-password">New password</label>
                <input
                  id="rp-password"
                  type="password"
                  required
                  autoComplete="new-password"
                  className="input"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                />
              </div>
              <div>
                <label className="label" htmlFor="rp-confirm">Confirm new password</label>
                <input
                  id="rp-confirm"
                  type="password"
                  required
                  autoComplete="new-password"
                  className="input"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                />
              </div>
              <button type="submit" disabled={submitting} className="btn-primary w-full justify-center">
                {submitting && <Loader2 className="h-4 w-4 animate-spin" />}
                Update Password
              </button>
              <div className="text-center text-xs text-slate-500">
                <Link href="/signin" className="hover:underline">Back to Sign In</Link>
              </div>
            </form>
          )}
        </div>
      </div>
    </div>
  );
}

export default function ResetPasswordPage() {
  return (
    <Suspense fallback={<div className="flex min-h-screen items-center justify-center"><Loader2 className="h-5 w-5 animate-spin text-slate-400" /></div>}>
      <ResetPasswordForm />
    </Suspense>
  );
}
