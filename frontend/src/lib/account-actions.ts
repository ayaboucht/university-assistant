"use server";

import { revalidatePath } from "next/cache";
import { cookies } from "next/headers";

import { fetchBackend } from "@/lib/api";
import { errorMessage, readApiResponse } from "@/lib/api-response";
import type { components } from "@/lib/api-schema";
import { SESSION_COOKIE } from "@/lib/auth-shared";

type AccountChange = components["schemas"]["AccountUpdate"];
type AccountMutation = { error?: string };

async function mutateAccount(
  id: string,
  method: "PATCH" | "DELETE",
  changes?: AccountChange,
): Promise<AccountMutation> {
  const token = (await cookies()).get(SESSION_COOKIE)?.value;
  if (!token) {
    return { error: "Connecte-toi pour continuer." };
  }
  if (typeof id !== "string" || !id.trim()) {
    return { error: "Ce compte est introuvable." };
  }

  try {
    const response = await fetchBackend(`/admin/users/${encodeURIComponent(id)}`, {
      method,
      ...(changes === undefined ? {} : {
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(changes),
      }),
    }, token);
    await readApiResponse(response);
    revalidatePath("/admin/comptes");
    return {};
  } catch (error) {
    return { error: errorMessage(error) };
  }
}

export async function updateAccount(
  id: string,
  changes: AccountChange,
): Promise<AccountMutation> {
  return mutateAccount(id, "PATCH", changes);
}

export async function deleteAccount(id: string): Promise<AccountMutation> {
  return mutateAccount(id, "DELETE");
}
