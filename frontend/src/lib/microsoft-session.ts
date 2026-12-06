import "server-only";

import { cookies } from "next/headers";

const LOGIN_COOKIE = "emsi_login_verifier";
const CALLBACK_PATH = "/auth/callback";
const LOGIN_TIMEOUT_SECONDS = 10 * 60;

export function frontendOrigin(): URL {
  return new URL(process.env.FRONTEND_URL ?? "http://127.0.0.1:3000");
}

export async function storeLoginVerifier(value: string): Promise<void> {
  (await cookies()).set(LOGIN_COOKIE, value, {
    httpOnly: true,
    sameSite: "lax",
    secure: frontendOrigin().protocol === "https:",
    path: CALLBACK_PATH,
    maxAge: value ? LOGIN_TIMEOUT_SECONDS : 0,
  });
}

export async function takeLoginVerifier(): Promise<string | undefined> {
  const value = (await cookies()).get(LOGIN_COOKIE)?.value;
  await storeLoginVerifier("");
  return value;
}

export function signInRedirect(path: string): Response {
  return new Response(null, {
    status: 303,
    headers: {
      Location: new URL(path, frontendOrigin()).href,
      "Cache-Control": "no-store",
      "Referrer-Policy": "no-referrer",
    },
  });
}
