"use client";

import React, { useState } from "react";
import Link from "next/link";
import { Briefcase, CheckCircle2, Loader2, XCircle } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { useAuth } from "@/components/AuthProvider";

function checkStrength(pw: string) {
  return [
    { ok: pw.length >= 10, label: "At least 10 characters" },
    { ok: /[A-Z]/.test(pw), label: "One uppercase letter" },
    { ok: /[a-z]/.test(pw), label: "One lowercase letter" },
    { ok: /\d/.test(pw), label: "One number" },
    { ok: /[^A-Za-z0-9]/.test(pw), label: "One special character" },
  ];
}

export default function SignUpPage() {
  const { backendOffline, error: authError, refreshUser } = useAuth();
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [acceptTerms, setAcceptTerms] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [successMessage, setSuccessMessage] = useState("");

  const rules = checkStrength(password);
  const allStrong = rules.every((r) => r.ok);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    if (password !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }
    if (!allStrong) {
      setError("Please satisfy all password strength requirements.");
      return;
    }
    if (!acceptTerms) {
      setError("You must accept the Terms of Service and Privacy Policy.");
      return;
    }
    setSubmitting(true);
    try {
      const res = await apiRequest<{ detail: string }>("/auth/register/", {
        method: "POST",
        body: JSON.stringify({
          full_name: fullName.trim(),
          email: email.trim().toLowerCase(),
          password,
          confirm_password: confirmPassword,
          accept_terms: acceptTerms,
        }),
      });
      setSuccessMessage(res.detail);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Registration failed.");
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
          <h1 className="text-2xl font-semibold tracking-tight">Create your JobPilot account</h1>
          <p className="mt-1 text-sm text-slate-500">
            Independent, isolated storage for your resumes, memory &amp; applications
          </p>
        </div>

        <div className="card p-6">
          {successMessage ? (
            <div className="space-y-4 text-center">
              <CheckCircle2 className="mx-auto h-10 w-10 text-emerald-600" />
              <h2 className="text-lg font-semibold">Check your email</h2>
              <p className="text-sm text-slate-600 dark:text-slate-400">{successMessage}</p>
              <p className="rounded-lg bg-slate-50 p-3 text-xs text-slate-500 dark:bg-slate-800/50">
                Local development tip: verification emails are saved under <code>backend/logs/emails/</code> when SMTP is not configured.
              </p>
              <div className="flex justify-center gap-3 pt-2">
                <Link href="/verify-email" className="btn-secondary">Enter token manually</Link>
                <Link href="/signin" className="btn-primary">Go to Sign In</Link>
              </div>
            </div>
          ) : (
            <form onSubmit={handleSubmit} className="space-y-4">
              {backendOffline && (
                <div className="flex items-center justify-between gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800 dark:border-amber-900/50 dark:bg-amber-950/30 dark:text-amber-300">
                  <span>{authError || "Backend server is unreachable on http://127.0.0.1:8000."}</span>
                  <button
                    type="button"
                    onClick={() => refreshUser()}
                    className="shrink-0 underline font-medium"
                  >
                    Retry
                  </button>
                </div>
              )}
              {error && (
                <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700 dark:border-red-900/50 dark:bg-red-950/30 dark:text-red-300">
                  {error}
                </div>
              )}

              <div>
                <label className="label" htmlFor="signup-name">Full name</label>
                <input
                  id="signup-name"
                  type="text"
                  required
                  autoComplete="name"
                  className="input"
                  placeholder="Aarav Sharma"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                />
              </div>

              <div>
                <label className="label" htmlFor="signup-email">Email address</label>
                <input
                  id="signup-email"
                  type="email"
                  required
                  autoComplete="email"
                  className="input"
                  placeholder="you@example.com"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                />
              </div>

              <div>
                <label className="label" htmlFor="signup-password">Password</label>
                <input
                  id="signup-password"
                  type="password"
                  required
                  autoComplete="new-password"
                  className="input"
                  placeholder="Strong password (10+ chars)"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                />
                {password && (
                  <ul className="mt-2 grid grid-cols-2 gap-1 text-[11px]">
                    {rules.map((r) => (
                      <li
                        key={r.label}
                        className={`flex items-center gap-1 ${r.ok ? "text-emerald-600" : "text-slate-400"}`}
                      >
                        {r.ok ? <CheckCircle2 className="h-3 w-3" /> : <XCircle className="h-3 w-3" />}
                        {r.label}
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              <div>
                <label className="label" htmlFor="signup-confirm">Confirm password</label>
                <input
                  id="signup-confirm"
                  type="password"
                  required
                  autoComplete="new-password"
                  className="input"
                  placeholder="Re-enter your password"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                />
              </div>

              <label className="flex items-start gap-2 text-xs text-slate-600 dark:text-slate-400">
                <input
                  type="checkbox"
                  required
                  checked={acceptTerms}
                  onChange={(e) => setAcceptTerms(e.target.checked)}
                  className="mt-0.5 rounded border-slate-300"
                />
                <span>
                  I agree to the Terms of Service and Privacy Policy. My resumes and personal data stay isolated to my account.
                </span>
              </label>

              <button type="submit" disabled={submitting} className="btn-primary w-full justify-center">
                {submitting && <Loader2 className="h-4 w-4 animate-spin" />}
                Create Account
              </button>

              <div className="border-t border-slate-100 pt-3 text-center text-xs text-slate-500 dark:border-slate-800">
                Already have an account?{" "}
                <Link href="/signin" className="font-medium text-slate-900 hover:underline dark:text-slate-100">
                  Sign in
                </Link>
              </div>
            </form>
          )}
        </div>
      </div>
    </div>
  );
}
