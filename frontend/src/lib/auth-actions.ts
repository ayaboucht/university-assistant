"use server";

import { cookies } from "next/headers";
import { redirect } from "next/navigation";

import { fetchBackend } from "@/lib/api";
import { ApiError, errorMessage, readApiResponse } from "@/lib/api-response";
import type { components } from "@/lib/api-schema";
import { SESSION_COOKIE } from "@/lib/auth-shared";
import { endSession, startSession } from "@/lib/session";

type LoginState = { email?: string; error?: string };
type RequestState = LoginState & { sent?: boolean };
type PasswordState = { error?: string; success?: boolean };

export async function loginWithPassword(
  _state: LoginState,
  form: FormData,
): Promise<LoginState> {
  const email = form.get("email");
  const password = form.get("password");
  if (typeof email !== "string" || typeof password !== "string" || !email.trim() || !password) {
    return { error: "Renseigne ton adresse académique et ton mot de passe." };
  }

  try {
    const response = await fetchBackend("/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password }),
    });
    const token = await readApiResponse<components["schemas"]["TokenResponse"]>(response);
    await startSession(token.access_token);
  } catch (error) {
    return { email, error: errorMessage(error) };
  }
  redirect("/chat");
}

export async function requestAccount(
  _state: RequestState,
  form: FormData,
): Promise<RequestState> {
  return submitEmailRequest("/auth/access-requests", form);
}

export async function requestPasswordReset(
  _state: RequestState,
  form: FormData,
): Promise<RequestState> {
  return submitEmailRequest("/auth/password/forgot", form);
}

async function submitEmailRequest(path: string, form: FormData): Promise<RequestState> {
  const email = form.get("email");
  if (typeof email !== "string" || !email.trim()) {
    return { error: "Renseigne ton adresse académique." };
  }
  try {
    const response = await fetchBackend(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email }),
    });
    if (!response.ok) {
      await readApiResponse(response);
    }
    return { email, sent: true };
  } catch (error) {
    return { email, error: errorMessage(error) };
  }
}

export async function changePassword(
  _state: PasswordState,
  form: FormData,
): Promise<PasswordState> {
  const result = await changeSessionPassword(form, false);
  if (result.error) return result;
  redirect("/chat");
}

export async function changePersonalPassword(
  _state: PasswordState,
  form: FormData,
): Promise<PasswordState> {
  return changeSessionPassword(form, true);
}

function readPassword(form: FormData): { password: string } | { error: string } {
  const password = form.get("password");
  if (typeof password !== "string" || !password) {
    return { error: "Renseigne ton nouveau mot de passe." };
  }
  if (password !== form.get("password_confirmation")) {
    return { error: "Les deux mots de passe doivent être identiques." };
  }
  return { password };
}

async function changeSessionPassword(form: FormData, personal: boolean): Promise<PasswordState> {
  const token = (await cookies()).get(SESSION_COOKIE)?.value;
  if (!token) {
    redirect("/login");
  }
  const result = readPassword(form);
  if ("error" in result) return result;
  const currentPassword = form.get("current_password");
  if (personal && (typeof currentPassword !== "string" || !currentPassword)) {
    return { error: "Renseigne ton mot de passe actuel." };
  }
  try {
    const response = await fetchBackend(personal ? "/auth/password/change" : "/auth/change-password", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(personal
        ? { password: result.password, current_password: currentPassword }
        : { password: result.password }),
    }, token);
    const session = await readApiResponse<components["schemas"]["TokenResponse"]>(response);
    await startSession(session.access_token);
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) {
      await endSession();
      redirect("/login");
    }
    return { error: errorMessage(error) };
  }
  return { success: true };
}

export async function resetPassword(
  _state: PasswordState,
  form: FormData,
): Promise<PasswordState> {
  const result = readPassword(form);
  if ("error" in result) return result;
  const token = form.get("reset_token");
  if (typeof token !== "string" || !token) {
    return { error: "Le lien de récupération est incomplet." };
  }
  try {
    const response = await fetchBackend("/auth/password/reset", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ token, password: result.password }),
    });
    await readApiResponse(response);
    await endSession();
  } catch (error) {
    return { error: errorMessage(error) };
  }
  redirect("/login?reset=success");
}

export async function logout(): Promise<void> {
  await endSession();
  redirect("/login");
}
