import { fetchBackend } from "@/lib/api";
import type { components } from "@/lib/api-schema";
import { signInRedirect, takeLoginVerifier } from "@/lib/microsoft-session";
import { startSession } from "@/lib/session";

export async function GET(request: Request) {
  const code = new URL(request.url).searchParams.get("code");
  const codeVerifier = await takeLoginVerifier();
  if (!code || !codeVerifier) {
    return signInRedirect("/login?error=microsoft-login");
  }
  const response = await fetchBackend("/auth/token", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ code, code_verifier: codeVerifier }),
  });
  if (!response.ok) {
    return signInRedirect(
      response.status === 403
        ? "/login?error=microsoft-account"
        : "/login?error=microsoft-login",
    );
  }
  const token: components["schemas"]["TokenResponse"] = await response.json();
  await startSession(token.access_token);
  return signInRedirect("/chat");
}
