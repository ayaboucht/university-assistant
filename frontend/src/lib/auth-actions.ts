"use server";

import { redirect } from "next/navigation";

import { fetchBackend } from "@/lib/api";
import { errorMessage, readApiResponse } from "@/lib/api-response";
import type { components } from "@/lib/api-schema";
import { endSession, startSession } from "@/lib/session";

type LoginState = { email?: string; error?: string };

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

export async function logout(): Promise<void> {
  await endSession();
  redirect("/login");
}
