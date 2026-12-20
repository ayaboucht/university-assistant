import "server-only";

import { cookies } from "next/headers";

import { SESSION_COOKIE } from "@/lib/auth-shared";

const REQUEST_TIMEOUT_MS = 120_000;
const FORWARDED_RESPONSE_HEADERS = ["content-type", "www-authenticate", "allow"];

type BackendRequest = RequestInit & { duplex?: "half" };

export async function fetchBackend(
  path: string,
  init: BackendRequest = {},
  token?: string,
): Promise<Response> {
  try {
    const url = new URL(path, process.env.API_URL);
    const headers = new Headers(init.headers);
    if (token) {
      headers.set("Authorization", `Bearer ${token}`);
    }
    return await fetch(url, {
      ...init,
      headers,
      cache: "no-store",
      redirect: init.redirect ?? "error",
      signal: init.signal ?? AbortSignal.timeout(REQUEST_TIMEOUT_MS),
    });
  } catch {
    return Response.json(
      { detail: "Le serveur FastAPI est indisponible.", code: "API_UNAVAILABLE" },
      { status: 503 },
    );
  }
}

export async function forwardBackend(
  path: string,
  request: Request,
): Promise<Response> {
  const token = (await cookies()).get(SESSION_COOKIE)?.value;
  if (!token) {
    return Response.json(
      { detail: "Connecte-toi pour continuer.", code: "AUTH_REQUIRED" },
      { status: 401, headers: { "WWW-Authenticate": "Bearer" } },
    );
  }

  const contentType = request.headers.get("Content-Type");
  const upstream = await fetchBackend(
    path,
    {
      method: request.method,
      headers: contentType ? { "Content-Type": contentType } : undefined,
      body: request.body,
      duplex: "half",
      signal: request.signal,
    },
    token,
  );
  const headers = new Headers({ "Cache-Control": "no-store" });
  for (const name of FORWARDED_RESPONSE_HEADERS) {
    const value = upstream.headers.get(name);
    if (value) {
      headers.set(name, value);
    }
  }
  return new Response(upstream.body, { status: upstream.status, headers });
}
