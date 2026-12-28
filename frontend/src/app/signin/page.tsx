"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Briefcase, Loader2, ShieldCheck } from "lucide-react";
import { ApiError, apiRequest } from "@/lib/api";
import type { User } from "@/lib/types";
import { useAuth } from "@/components/AuthProvider";

function SignInForm() {
  const { user, loading, setUser, backendOffline, error: authError, refreshUser } = useAuth();
  const router = useRouter();
  const searchParams = useSearchParams();
  const rawNext = searchParams.get("next") || "/dashboard";
  const nextPath = rawNext.startsWith("/") && !rawNext.startsWith("//") ? rawNext : "/dashboard";

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [rememberMe, setRememberMe] = useState(false);
  const [mfaRequired, setMfaRequired] = useState(false);
  const [mfaCode, setMfaCode] = useState("");
  const [unverifiedEmail, setUnverifiedEmail] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    if (!loading && user) {
      router.replace(nextPath);
    }
  }, [loading, user, router, nextPath]);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setNotice("");
    setSubmitting(true);
    try {
      const res = await apiRequest<{ user: User }>("/auth/login/", {
        method: "POST",
        body: JSON.stringify({
          email: email.trim().toLowerCase(),
          password,
          remember_me: rememberMe,
          mfa_code: mfaRequired ? mfaCode.trim() : "",
        }),
      });
      setUser(res.user);
      router.replace(nextPath);
    } catch (err) {
      if (err instanceof ApiError) {
        if (err.code === "mfa_required") {
          setMfaRequired(true);
          setNotice("Enter the 6-digit code from your authenticator app to finish signing in.");
        } else if (err.code === "email_not_verified") {
          setUnverifiedEmail(true);
          setError(err.message);
        } else {
          setError(err.message);
        }
      } else {
        setError("Could not sign in. Please try again.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  async function handleResendVerification() {
    setError("");
    setNotice("");
    try {
      const res = await apiRequest<{ detail: string }>("/auth/resend-verification/", {
        method: "POST",
        body: JSON.stringify({ email: email.trim().toLowerCase() }),
      });
      setNotice(res.detail);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not resend verification email.");
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 px-4 py-12 dark:bg-slate-950">
      <div className="w-full max-w-md space-y-6">
        <div className="flex flex-col items-center text-center">
          <div className="mb-3 flex h-11 w-11 items-center justify-center rounded-xl bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900">
            <Briefcase className="h-5 w-5" />
          </div>
          <h1 className="text-2xl font-semibold tracking-tight">Sign in to JobPilot</h1>
          <p className="mt-1 text-sm text-slate-500">
            Your private AI job discovery and application workspace
          </p>
        </div>

        <form onSubmit={handleSubmit} className="card space-y-4 p-6">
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
              {unverifiedEmail && (
                <button
                  type="button"
                  onClick={handleResendVerification}
                  className="ml-2 underline font-medium"
                >
                  Resend verification email
                </button>
              )}
            </div>
          )}
          {notice && (
            <div className="rounded-lg border border-blue-200 bg-blue-50 px-3 py-2 text-sm text-blue-700 dark:border-blue-900/50 dark:bg-blue-950/30 dark:text-blue-300">
              {notice}
            </div>
          )}

          <div>
            <label className="label" htmlFor="signin-email">Email address</label>
            <input
              id="signin-email"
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
            <div className="mb-1 flex items-center justify-between">
              <label className="label mb-0" htmlFor="signin-password">Password</label>
              <Link href="/forgot-password" className="text-xs font-medium text-blue-600 hover:underline dark:text-blue-400">
                Forgot password?
              </Link>
            </div>
            <input
              id="signin-password"
              type="password"
              required
              autoComplete="current-password"
              className="input"
              placeholder="••••••••••"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </div>

          {mfaRequired && (
            <div>
              <label className="label flex items-center gap-1.5" htmlFor="signin-mfa">
                <ShieldCheck className="h-3.5 w-3.5 text-emerald-600" /> Authenticator code (TOTP)
              </label>
              <input
                id="signin-mfa"
                type="text"
                inputMode="numeric"
                autoComplete="one-time-code"
                required
                maxLength={8}
                className="input tracking-widest"
                placeholder="123456"
                value={mfaCode}
                onChange={(e) => setMfaCode(e.target.value)}
              />
            </div>
          )}

          <label className="flex items-center gap-2 text-xs text-slate-600 dark:text-slate-400">
            <input
              type="checkbox"
              checked={rememberMe}
              onChange={(e) => setRememberMe(e.target.checked)}
              className="rounded border-slate-300"
            />
            Remember me on this device (14 days)
          </label>

          <button type="submit" disabled={submitting} className="btn-primary w-full justify-center">
            {submitting && <Loader2 className="h-4 w-4 animate-spin" />}
            {mfaRequired ? "Verify & Sign In" : "Sign In"}
          </button>

          <div className="border-t border-slate-100 pt-3 text-center text-xs text-slate-500 dark:border-slate-800">
            New to JobPilot?{" "}
            <Link href="/signup" className="font-medium text-slate-900 hover:underline dark:text-slate-100">
              Create an account
            </Link>
          </div>
        </form>

        <p className="text-center text-[11px] text-slate-400">
          Protected with HttpOnly server sessions, CSRF validation, Argon2id password hashing, and strict per-user data isolation.
        </p>
      </div>
    </div>
  );
}

export default function SignInPage() {
  return (
    <Suspense fallback={<div className="flex min-h-screen items-center justify-center"><Loader2 className="h-5 w-5 animate-spin text-slate-400" /></div>}>
      <SignInForm />
    </Suspense>
  );
}
