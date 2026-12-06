"use server";

import { redirect } from "next/navigation";

import { fetchBackend } from "@/lib/api";
import { errorMessage, readApiResponse } from "@/lib/api-response";
import type { components } from "@/lib/api-schema";
import { endSession, startSession } from "@/lib/session";

type LoginState = { email?: string; error?: string };
type RegistrationState = LoginState & { sent?: boolean; enteringCode?: boolean };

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

async function requestRegistrationCode(email: string): Promise<RegistrationState> {
  try {
    const response = await fetchBackend("/auth/register/code", {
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

export async function registerAccount(
  state: RegistrationState,
  form: FormData,
): Promise<RegistrationState> {
  const email = form.get("email");
  if (typeof email !== "string" || !email.trim()) {
    return { ...state, error: "Renseigne ton adresse académique." };
  }
  if (form.get("intent") === "send-code") {
    const result = await requestRegistrationCode(email);
    return { ...state, ...result, error: result.error };
  }

  const retry = { ...state, email, enteringCode: true };
  const password = form.get("password");
  const code = form.get("code");
  if (typeof password !== "string" || !password ||
      typeof code !== "string" || !code.trim()) {
    return { ...retry, error: "Renseigne ton mot de passe et ton code." };
  }
  if (password !== form.get("password_confirmation")) {
    return { ...retry, error: "Les deux mots de passe doivent être identiques." };
  }
  try {
    const response = await fetchBackend("/auth/register", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password, code: code.trim() }),
    });
    const token = await readApiResponse<components["schemas"]["TokenResponse"]>(response);
    await startSession(token.access_token);
  } catch (error) {
    return { ...retry, error: errorMessage(error) };
  }
  redirect("/chat");
}

export async function logout(): Promise<void> {
  await endSession();
  redirect("/login");
}
