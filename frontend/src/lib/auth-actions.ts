"use server";

import { redirect } from "next/navigation";

import { fetchBackend } from "@/lib/api";
import type { components } from "@/lib/api-schema";
import { isRole, type Role } from "@/lib/auth-shared";
import { devLoginEnabled, mockBackendEnabled } from "@/lib/backend-config";
import { endSession, startMockSession, startSession } from "@/lib/session";

const DEV_ACCOUNTS: Record<Role, string> = {
  student: "etudiant@emsi-edu.ma",
  admin: "admin@emsi-edu.ma",
};

export async function loginAsDev(role: Role): Promise<void> {
  if (!devLoginEnabled() || !isRole(role)) {
    redirect("/login?error=dev-login");
  }
  if (mockBackendEnabled()) {
    await startMockSession({ email: DEV_ACCOUNTS[role], role });
  } else {
    const response = await fetchBackend("/auth/dev-login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ role }),
    });
    if (!response.ok) {
      redirect("/login?error=backend");
    }
    const token: components["schemas"]["TokenResponse"] = await response.json();
    await startSession(token.access_token);
  }
  redirect("/chat");
}

export async function logout(): Promise<void> {
  await endSession();
  redirect("/login");
}
