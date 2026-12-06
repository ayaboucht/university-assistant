"use server";

import { cookies } from "next/headers";

import { fetchBackend } from "@/lib/api";
import { errorMessage, readApiResponse } from "@/lib/api-response";
import type { components } from "@/lib/api-schema";
import { SESSION_COOKIE, type Role } from "@/lib/auth-shared";

type InvitationState = {
  email?: string;
  role?: Role;
  error?: string;
  invitation?: components["schemas"]["InvitationResponse"];
};

type PromotionState = { email?: string; error?: string; promotedEmail?: string };

export async function createInvitation(
  _state: InvitationState,
  form: FormData,
): Promise<InvitationState> {
  const token = (await cookies()).get(SESSION_COOKIE)?.value;
  if (!token) {
    return { error: "Connecte-toi pour continuer." };
  }
  const email = form.get("email");
  const role = form.get("role");
  if (typeof email !== "string" || !email.trim() ||
      (role !== "student" && role !== "admin")) {
    return { error: "Renseigne une adresse académique et choisis un rôle." };
  }

  try {
    const response = await fetchBackend("/admin/users/invitations", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, role }),
    }, token);
    const invitation = await readApiResponse<components["schemas"]["InvitationResponse"]>(
      response,
    );
    return { invitation };
  } catch (error) {
    return { email, role, error: errorMessage(error) };
  }
}

export async function promoteAccount(
  _state: PromotionState,
  form: FormData,
): Promise<PromotionState> {
  const token = (await cookies()).get(SESSION_COOKIE)?.value;
  if (!token) {
    return { error: "Connecte-toi pour continuer." };
  }
  const email = form.get("email");
  if (typeof email !== "string" || !email.trim()) {
    return { error: "Renseigne l’adresse académique du compte." };
  }
  try {
    const response = await fetchBackend("/admin/users/promotions", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email }),
    }, token);
    const profile = await readApiResponse<components["schemas"]["UserResponse"]>(response);
    return { promotedEmail: profile.email };
  } catch (error) {
    return { email, error: errorMessage(error) };
  }
}
