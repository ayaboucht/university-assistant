const REQUEST_ERROR = "La requête a échoué. Réessaie dans un instant.";

export class ApiError extends Error {
  constructor(public readonly status: number, message: string) {
    super(message);
  }
}

export async function readApiResponse<T>(response: Response): Promise<T> {
  if (response.ok) {
    return response.status === 204 ? (undefined as T) : response.json();
  }
  const body: unknown = await response.json().catch(() => null);
  const detail =
    typeof body === "object" && body !== null && "detail" in body &&
    typeof body.detail === "string" ? body.detail : REQUEST_ERROR;
  throw new ApiError(response.status, detail);
}

export async function requestApi<T>(path: string, init?: RequestInit): Promise<T> {
  return readApiResponse<T>(await fetch(path, { ...init, cache: "no-store" }));
}

export function errorMessage(error: unknown): string {
  return error instanceof ApiError ? error.message : REQUEST_ERROR;
}
