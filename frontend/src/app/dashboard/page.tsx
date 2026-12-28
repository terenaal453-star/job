"use client";

import React from "react";
import { useAuth } from "@/components/AuthProvider";
import { DashboardApp } from "@/components/DashboardApp";
import { ProtectedRoute } from "@/components/ProtectedRoute";

export default function DashboardPage() {
  return (
    <ProtectedRoute>
      <DashboardInner />
    </ProtectedRoute>
  );
}

function DashboardInner() {
  const { user } = useAuth();
  if (!user) return null;
  // Keyed by user.id so switching accounts immediately discards all React view state
  return <DashboardApp key={user.id} />;
}
