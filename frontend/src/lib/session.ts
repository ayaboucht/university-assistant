import { cookies } from "next/headers";

import { isRole, SESSION_COOKIE, type Session } from "@/lib/auth-shared";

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

export async function getSession(): Promise<Session | null> {
  const cookieStore = await cookies();
  const raw = cookieStore.get(SESSION_COOKIE)?.value;
  return raw ? decode(raw) : null;
}

export async function startSession(session: Session): Promise<void> {
  const cookieStore = await cookies();
  cookieStore.set(SESSION_COOKIE, encode(session), {
    httpOnly: true,
    sameSite: "lax",
    secure: process.env.NODE_ENV === "production",
    path: "/",
    maxAge: SESSION_MAX_AGE_SECONDS,
  });
}

export async function endSession(): Promise<void> {
  const cookieStore = await cookies();
  cookieStore.delete(SESSION_COOKIE);
}