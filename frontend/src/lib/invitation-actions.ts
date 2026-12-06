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
