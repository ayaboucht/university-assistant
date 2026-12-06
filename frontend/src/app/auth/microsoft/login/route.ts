import { createHash, randomBytes } from "node:crypto";

import { fetchBackend } from "@/lib/api";
import {
  frontendOrigin,
  signInRedirect,
  storeLoginVerifier,
} from "@/lib/microsoft-session";

export async function GET(request: Request) {
  if (request.headers.get("Host") !== frontendOrigin().host) {
    return signInRedirect("/auth/microsoft/login");
  }
  const verifier = randomBytes(32).toString("base64url");
  const challenge = createHash("sha256").update(verifier).digest("hex");
  const response = await fetchBackend(
    `/auth/microsoft/login?code_challenge=${challenge}`,
    { redirect: "manual" },
  );
  const location = response.headers.get("Location");
  if (response.status !== 303 || !location) {
    return signInRedirect("/login?error=microsoft-unavailable");
  }
  await storeLoginVerifier(verifier);
  return signInRedirect(location);
}
