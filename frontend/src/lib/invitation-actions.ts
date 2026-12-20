"use server";

import { revalidatePath } from "next/cache";
import { cookies } from "next/headers";

import { fetchBackend } from "@/lib/api";
import { errorMessage, readApiResponse } from "@/lib/api-response";
import type { components } from "@/lib/api-schema";
import { SESSION_COOKIE, type Role } from "@/lib/auth-shared";

type InvitationState = {
  email?: string;
  role?: Role;
  error?: string;
  invitedEmail?: string;
  invitedRole?: Role;
};

export async function createInvitation(
  _state: InvitationState,
  form: FormData,
): Promise<InvitationState> {
  const role = form.get("role");
  if (role !== "student" && role !== "admin") {
    const email = form.get("email");
    return {
      email: typeof email === "string" ? email : undefined,
      error: "Choisis le rôle du compte.",
    };
  }
  return sendInvitation("/admin/users", form, role);
}

export async function resendInvitation(
  _state: InvitationState,
  form: FormData,
): Promise<InvitationState> {
  return sendInvitation("/admin/users/invitations/resend", form);
}

async function sendInvitation(
  path: string,
  form: FormData,
  role?: Role,
): Promise<InvitationState> {
  const token = (await cookies()).get(SESSION_COOKIE)?.value;
  if (!token) {
    return { error: "Connecte-toi pour continuer." };
  }
  const email = form.get("email");
  if (typeof email !== "string" || !email.trim()) {
    return { role, error: "Renseigne une adresse académique." };
  }

  try {
    const response = await fetchBackend(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(role === undefined ? { email } : { email, role }),
    }, token);
    const invitation = await readApiResponse<components["schemas"]["InvitedUserResponse"]>(
      response,
    );
    revalidatePath("/admin/comptes");
    return { invitedEmail: invitation.email, invitedRole: invitation.role };
  } catch (error) {
    return { email, role, error: errorMessage(error) };
  }
}
