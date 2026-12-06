import "server-only";

import { cookies } from "next/headers";
import { cache } from "react";

import { fetchBackend } from "@/lib/api";
import type { components } from "@/lib/api-schema";
import { isRole, SESSION_COOKIE, type Session } from "@/lib/auth-shared";
import { mockBackendEnabled } from "@/lib/backend-config";

const SESSION_MAX_AGE_SECONDS = 60 * 60 * 8;

function encode(session: Session): string {
  return Buffer.from(JSON.stringify(session), "utf8").toString("base64url");
}

function decode(raw: string): Session | null {
  try {
    const data: unknown = JSON.parse(
      Buffer.from(raw, "base64url").toString("utf8"),
    );
    if (typeof data !== "object" || data === null) {
      return null;
    }
    const { email, role } = data as Record<string, unknown>;
    if (typeof email === "string" && isRole(role)) {
      return { email, role };
    }
  } catch {
    // Cookie invalide : traité comme une absence de session.
  }
  return null;
}

export const getSession = cache(async (): Promise<Session | null> => {
  const cookieStore = await cookies();
  const raw = cookieStore.get(SESSION_COOKIE)?.value;
  if (!raw) {
    return null;
  }
  if (mockBackendEnabled()) {
    return decode(raw);
  }
  const response = await fetchBackend("/auth/me", {}, raw);
  if (!response.ok) {
    return null;
  }
  const profile: components["schemas"]["UserResponse"] = await response.json();
  return {
    email: profile.email,
    role: profile.role,
    name: profile.name,
    firstName: profile.first_name,
  };
});

export async function startSession(token: string): Promise<void> {
  const cookieStore = await cookies();
  cookieStore.set(SESSION_COOKIE, token, {
    httpOnly: true,
    sameSite: "lax",
    secure: process.env.NODE_ENV === "production",
    path: "/",
    maxAge: SESSION_MAX_AGE_SECONDS,
  });
}

export async function startMockSession(session: Session): Promise<void> {
  await startSession(encode(session));
}

export async function endSession(): Promise<void> {
  const cookieStore = await cookies();
  cookieStore.delete(SESSION_COOKIE);
}
