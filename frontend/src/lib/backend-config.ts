import "server-only";

export function devLoginEnabled(): boolean {
  return process.env.NODE_ENV === "development" && process.env.DEV_LOGIN === "true";
}

export function mockBackendEnabled(): boolean {
  return devLoginEnabled() && process.env.MOCK_BACKEND === "true";
}
