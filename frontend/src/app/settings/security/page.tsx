"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowLeft,
  Download,
  KeyRound,
  Laptop,
  Loader2,
  LogOut,
  ShieldCheck,
  Trash2,
} from "lucide-react";
import { apiRequest } from "@/lib/api";
import type { SessionRecord } from "@/lib/types";
import { useAuth } from "@/components/AuthProvider";
import { ProtectedRoute } from "@/components/ProtectedRoute";

export default function SecuritySettingsPage() {
  return (
    <ProtectedRoute>
      <SecuritySettingsInner />
    </ProtectedRoute>
  );
}

function SecuritySettingsInner() {
  const { user, refreshUser, logout } = useAuth();
  const router = useRouter();

  const [sessions, setSessions] = useState<SessionRecord[]>([]);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  // Password change
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [pwBusy, setPwBusy] = useState(false);

  // MFA
  const [mfaSetup, setMfaSetup] = useState<{ secret: string; otpauth_uri: string } | null>(null);
  const [mfaCode, setMfaCode] = useState("");
  const [disableMfaPassword, setDisableMfaPassword] = useState("");
  const [disableMfaCode, setDisableMfaCode] = useState("");
  const [mfaBusy, setMfaBusy] = useState(false);

  // Delete account
  const [deletePassword, setDeletePassword] = useState("");
  const [deleteConfirm, setDeleteConfirm] = useState(false);
  const [deleteBusy, setDeleteBusy] = useState(false);

  const loadSessions = useCallback(async () => {
    try {
      const data = await apiRequest<SessionRecord[]>("/auth/sessions/");
      setSessions(data);
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    loadSessions();
  }, [loadSessions]);

  async function handleChangePassword(e: React.FormEvent) {
    e.preventDefault();
    setNotice("");
    setError("");
    setPwBusy(true);
    try {
      const res = await apiRequest<{ detail: string }>("/auth/change-password/", {
        method: "POST",
        body: JSON.stringify({
          current_password: currentPassword,
          new_password: newPassword,
          confirm_password: confirmPassword,
        }),
      });
      setNotice(res.detail);
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      await loadSessions();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not change password.");
    } finally {
      setPwBusy(false);
    }
  }

  async function handleRevokeSession(id: string) {
    setNotice("");
    setError("");
    try {
      const res = await apiRequest<{ detail: string; logged_out_current: boolean }>(`/auth/sessions/${id}/`, {
        method: "DELETE",
      });
      if (res.logged_out_current) {
        await logout();
        router.replace("/signin");
        return;
      }
      setNotice(res.detail);
      await loadSessions();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to revoke session.");
    }
  }

  async function handleLogoutAll(includeCurrent: boolean) {
    setNotice("");
    setError("");
    try {
      const res = await apiRequest<{ detail: string }>("/auth/sessions/logout-all/", {
        method: "POST",
        body: JSON.stringify({ include_current: includeCurrent }),
      });
      if (includeCurrent) {
        await logout();
        router.replace("/signin");
        return;
      }
      setNotice(res.detail);
      await loadSessions();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not sign out sessions.");
    }
  }

  async function handleMfaSetup() {
    setNotice("");
    setError("");
    setMfaBusy(true);
    try {
      const data = await apiRequest<{ secret: string; otpauth_uri: string }>("/auth/mfa/setup/", {
        method: "POST",
      });
      setMfaSetup(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start MFA setup.");
    } finally {
      setMfaBusy(false);
    }
  }

  async function handleMfaEnable(e: React.FormEvent) {
    e.preventDefault();
    setNotice("");
    setError("");
    setMfaBusy(true);
    try {
      const res = await apiRequest<{ detail: string }>("/auth/mfa/enable/", {
        method: "POST",
        body: JSON.stringify({ code: mfaCode.trim() }),
      });
      setNotice(res.detail);
      setMfaSetup(null);
      setMfaCode("");
      await refreshUser();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Invalid MFA code.");
    } finally {
      setMfaBusy(false);
    }
  }

  async function handleMfaDisable(e: React.FormEvent) {
    e.preventDefault();
    setNotice("");
    setError("");
    setMfaBusy(true);
    try {
      const res = await apiRequest<{ detail: string }>("/auth/mfa/disable/", {
        method: "POST",
        body: JSON.stringify({
          password: disableMfaPassword,
          code: disableMfaCode.trim(),
        }),
      });
      setNotice(res.detail);
      setDisableMfaPassword("");
      setDisableMfaCode("");
      await refreshUser();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not disable MFA.");
    } finally {
      setMfaBusy(false);
    }
  }

  async function handleExportData() {
    try {
      const data = await apiRequest("/auth/export/");
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "jobpilot_my_data_export.json";
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Export failed.");
    }
  }

  async function handleDeleteAccount(e: React.FormEvent) {
    e.preventDefault();
    if (!deleteConfirm) return;
    setError("");
    setDeleteBusy(true);
    try {
      await apiRequest("/auth/account/", {
        method: "DELETE",
        body: JSON.stringify({ password: deletePassword, confirm_delete: true }),
      });
      await logout();
      router.replace("/signup");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete account.");
    } finally {
      setDeleteBusy(false);
    }
  }

  return (
    <div className="min-h-screen bg-slate-50 p-5 md:p-10 dark:bg-slate-950">
      <div className="mx-auto max-w-3xl space-y-6">
        <div className="flex items-center justify-between">
          <div>
            <Link href="/dashboard" className="mb-2 inline-flex items-center gap-1.5 text-xs font-medium text-slate-500 hover:text-slate-900 dark:hover:text-slate-100">
              <ArrowLeft className="h-3.5 w-3.5" /> Back to Dashboard
            </Link>
            <h1 className="text-2xl font-semibold tracking-tight">Account Security</h1>
            <p className="text-sm text-slate-500">
              {user?.email} • Email {user?.email_verified ? "Verified" : "Unverified"} • TOTP MFA {user?.mfa_enabled ? "Enabled" : "Off"}
            </p>
          </div>
          <button onClick={handleExportData} className="btn-secondary">
            <Download className="h-4 w-4" /> Export My Data
          </button>
        </div>

        {notice && (
          <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-sm text-emerald-800 dark:border-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-300">
            {notice}
          </div>
        )}
        {error && (
          <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-2.5 text-sm text-red-700 dark:border-red-900 dark:bg-red-950/40 dark:text-red-300">
            {error}
          </div>
        )}

        {/* Active Sessions */}
        <section className="card space-y-4 p-6">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="flex items-center gap-2 text-base font-semibold">
              <Laptop className="h-4 w-4" /> Active Sessions
            </h2>
            <div className="flex gap-2">
              <button onClick={() => handleLogoutAll(false)} className="btn-secondary text-xs">
                Log out other devices
              </button>
              <button onClick={() => handleLogoutAll(true)} className="btn-secondary text-xs text-red-600">
                <LogOut className="h-3.5 w-3.5" /> Log out all
              </button>
            </div>
          </div>

          {sessions.length === 0 ? (
            <p className="text-xs text-slate-500">No tracked sessions found.</p>
          ) : (
            <div className="space-y-2">
              {sessions.map((s) => (
                <div
                  key={s.id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 px-3 py-2.5 text-xs dark:border-slate-800"
                >
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2 font-medium">
                      <span>{s.ip_address || "Local client"}</span>
                      {s.is_current && (
                        <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-[10px] font-semibold text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300">
                          Current
                        </span>
                      )}
                      {s.remember_me && (
                        <span className="rounded-full bg-blue-100 px-2 py-0.5 text-[10px] font-medium text-blue-700 dark:bg-blue-950 dark:text-blue-300">
                          Remembered
                        </span>
                      )}
                    </div>
                    <div className="truncate text-slate-500">{s.user_agent || "Unknown browser"}</div>
                  </div>
                  <button
                    onClick={() => handleRevokeSession(s.id)}
                    className="btn-secondary py-1 text-xs text-red-600"
                  >
                    Revoke
                  </button>
                </div>
              ))}
            </div>
          )}
        </section>

        {/* Change Password */}
        <section className="card space-y-4 p-6">
          <h2 className="flex items-center gap-2 text-base font-semibold">
            <KeyRound className="h-4 w-4" /> Change Password
          </h2>
          <form onSubmit={handleChangePassword} className="grid grid-cols-1 gap-3 md:grid-cols-3">
            <input
              type="password"
              required
              autoComplete="current-password"
              className="input"
              placeholder="Current password"
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
            />
            <input
              type="password"
              required
              autoComplete="new-password"
              className="input"
              placeholder="New password (10+ chars)"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
            />
            <input
              type="password"
              required
              autoComplete="new-password"
              className="input"
              placeholder="Confirm new password"
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
            />
            <div className="md:col-span-3 flex items-center justify-between">
              <span className="text-xs text-slate-500">Changing your password signs out all other active sessions.</span>
              <button type="submit" disabled={pwBusy} className="btn-primary">
                {pwBusy && <Loader2 className="h-4 w-4 animate-spin" />}
                Update Password
              </button>
            </div>
          </form>
        </section>

        {/* Two-Factor Authentication (TOTP) */}
        <section className="card space-y-4 p-6">
          <h2 className="flex items-center gap-2 text-base font-semibold">
            <ShieldCheck className="h-4 w-4" /> Two-Factor Authentication (TOTP)
          </h2>

          {user?.mfa_enabled ? (
            <form onSubmit={handleMfaDisable} className="space-y-3">
              <p className="text-sm text-emerald-700 dark:text-emerald-400">
                Two-factor authentication is currently enabled on your account.
              </p>
              <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                <input
                  type="password"
                  required
                  className="input"
                  placeholder="Confirm current password"
                  value={disableMfaPassword}
                  onChange={(e) => setDisableMfaPassword(e.target.value)}
                />
                <input
                  type="text"
                  inputMode="numeric"
                  className="input"
                  placeholder="6-digit TOTP code (recommended)"
                  value={disableMfaCode}
                  onChange={(e) => setDisableMfaCode(e.target.value)}
                />
              </div>
              <button type="submit" disabled={mfaBusy} className="btn-secondary text-red-600">
                Disable TOTP MFA
              </button>
            </form>
          ) : mfaSetup ? (
            <form onSubmit={handleMfaEnable} className="space-y-3">
              <p className="text-xs text-slate-600 dark:text-slate-400">
                Add this secret key to Google Authenticator, 1Password, or Authy, then enter the 6-digit code below.
              </p>
              <div className="rounded-lg bg-slate-100 p-3 font-mono text-xs break-all dark:bg-slate-800">
                <div><strong>Secret:</strong> {mfaSetup.secret}</div>
                <div className="mt-1 text-slate-500"><strong>URI:</strong> {mfaSetup.otpauth_uri}</div>
              </div>
              <div className="flex gap-2">
                <input
                  type="text"
                  inputMode="numeric"
                  required
                  maxLength={8}
                  className="input max-w-xs tracking-widest"
                  placeholder="Enter 6-digit code"
                  value={mfaCode}
                  onChange={(e) => setMfaCode(e.target.value)}
                />
                <button type="submit" disabled={mfaBusy} className="btn-primary">
                  Enable MFA
                </button>
              </div>
            </form>
          ) : (
            <div className="flex flex-wrap items-center justify-between gap-3">
              <p className="text-sm text-slate-500">
                Protect your account with a standard RFC 6238 TOTP authenticator app.
              </p>
              <button onClick={handleMfaSetup} disabled={mfaBusy} className="btn-secondary">
                Set up TOTP MFA
              </button>
            </div>
          )}
        </section>

        {/* Danger Zone: Delete Account */}
        <section className="card space-y-4 border-red-200 p-6 dark:border-red-900/60">
          <h2 className="flex items-center gap-2 text-base font-semibold text-red-700 dark:text-red-400">
            <Trash2 className="h-4 w-4" /> Delete Account &amp; Personal Data
          </h2>
          <p className="text-xs text-slate-600 dark:text-slate-400">
            Permanently deletes your account, uploaded resumes, tailored versions, Candidate Profile, Candidate Memory,
            application history, exported Excel trackers, and saved browser profiles. This action cannot be undone.
          </p>
          <form onSubmit={handleDeleteAccount} className="space-y-3">
            <input
              type="password"
              required
              autoComplete="current-password"
              className="input max-w-sm"
              placeholder="Enter your password to confirm"
              value={deletePassword}
              onChange={(e) => setDeletePassword(e.target.value)}
            />
            <label className="flex items-center gap-2 text-xs text-slate-600 dark:text-slate-400">
              <input
                type="checkbox"
                required
                checked={deleteConfirm}
                onChange={(e) => setDeleteConfirm(e.target.checked)}
              />
              I understand that all of my personal data and applications will be permanently deleted.
            </label>
            <button type="submit" disabled={deleteBusy || !deleteConfirm} className="btn-secondary border-red-300 text-red-700 hover:bg-red-50">
              {deleteBusy && <Loader2 className="h-4 w-4 animate-spin" />}
              Permanently Delete Account
            </button>
          </form>
        </section>
      </div>
    </div>
  );
}
