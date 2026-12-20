"use client";

import { useSyncExternalStore } from "react";

import { ChangePasswordForm } from "@/components/change-password-form";

function subscribeToFragment(listener: () => void) {
  window.addEventListener("hashchange", listener);
  return () => window.removeEventListener("hashchange", listener);
}

function getResetToken(): string {
  return new URLSearchParams(window.location.hash.slice(1)).get("token") ?? "";
}

export function ResetPasswordForm() {
  const token = useSyncExternalStore<string | null>(subscribeToFragment, getResetToken, () => null);

  if (token === null) {
    return <p role="status" className="text-center text-sm text-muted">Vérification du lien…</p>;
  }
  if (!token) {
    return <p role="alert" className="text-center text-sm text-red-700">Ce lien de récupération est incomplet.</p>;
  }
  return <ChangePasswordForm mode="recovery" resetToken={token} />;
}
