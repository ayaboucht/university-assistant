import "server-only";

import { cookies } from "next/headers";
import { cache } from "react";

import { fetchBackend } from "@/lib/api";
import type { components } from "@/lib/api-schema";
import { SESSION_COOKIE, type Session } from "@/lib/auth-shared";

const SESSION_MAX_AGE_SECONDS = 60 * 60 * 8;

export const getSession = cache(async (): Promise<Session | null> => {
  const cookieStore = await cookies();
  const raw = cookieStore.get(SESSION_COOKIE)?.value;
  if (!raw) {
    return null;
  }
  const response = await fetchBackend("/auth/me", {}, raw);
  if (!response.ok) {
    return null;
  }
  const profile: components["schemas"]["UserResponse"] = await response.json();
  return {
    email: profile.email,
    role: profile.role,
    isSuperAdmin: profile.is_super_admin,
    name: profile.name,
    firstName: profile.first_name,
    mustChangePassword: profile.must_change_password,
  };
});

export async function startSession(token: string): Promise<void> {
  const cookieStore = await cookies();
  cookieStore.set(SESSION_COOKIE, token, {
    httpOnly: true,
    sameSite: "lax",
    secure: process.env.FRONTEND_URL?.startsWith("https://") ?? false,
    path: "/",
    maxAge: SESSION_MAX_AGE_SECONDS,
  });
}

export async function endSession(): Promise<void> {
  const cookieStore = await cookies();
  cookieStore.delete(SESSION_COOKIE);
}
