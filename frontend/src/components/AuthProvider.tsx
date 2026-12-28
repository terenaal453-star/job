"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { ApiError, apiRequest, onBackendOnline, onUnauthorized } from "@/lib/api";
import type { User } from "@/lib/types";

interface AuthContextValue {
  user: User | null;
  loading: boolean;
  error: string;
  backendOffline: boolean;
  refreshUser: () => Promise<User | null>;
  setUser: (u: User | null) => void;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [backendOffline, setBackendOffline] = useState(false);

  const refreshUser = useCallback(async (attempt = 0): Promise<User | null> => {
    try {
      const me = await apiRequest<User>("/auth/me/", { timeoutMs: 20000 });
      setUser(me);
      setError("");
      setBackendOffline(false);
      if (me.preferences?.dark_mode) {
        document.documentElement.classList.add("dark");
      } else {
        document.documentElement.classList.remove("dark");
      }
      return me;
    } catch (err) {
      setUser(null);
      if (err instanceof ApiError) {
        if (err.isNetworkError || err.code === "backend_unreachable") {
          // Retry once briefly in case Next.js dev mode or Django was still warming up
          if (attempt === 0) {
            await new Promise((r) => setTimeout(r, 1500));
            return refreshUser(1);
          }
          setBackendOffline(true);
          setError(err.message);
        } else if (err.status !== 401 && err.status !== 403) {
          setBackendOffline(false);
          setError(err.message);
        } else {
          setBackendOffline(false);
          setError("");
        }
      } else {
        setBackendOffline(true);
        setError("Cannot reach the JobPilot backend server on http://127.0.0.1:8000.");
      }
      return null;
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refreshUser();
  }, [refreshUser]);

  useEffect(() => {
    const offUnauth = onUnauthorized(() => {
      setUser(null);
    });
    const offOnline = onBackendOnline(() => {
      setBackendOffline(false);
      setError("");
    });
    return () => {
      offUnauth();
      offOnline();
    };
  }, []);

  const logout = useCallback(async () => {
    try {
      await apiRequest("/auth/logout/", { method: "POST", timeoutMs: 12000 });
    } catch {
      // Still clear client state even if session already expired
    } finally {
      setUser(null);
      setError("");
      setBackendOffline(false);
      document.documentElement.classList.remove("dark");
    }
  }, []);

  return (
    <AuthContext.Provider
      value={{ user, loading, error, backendOffline, refreshUser, setUser, logout }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside <AuthProvider />");
  }
  return ctx;
}
