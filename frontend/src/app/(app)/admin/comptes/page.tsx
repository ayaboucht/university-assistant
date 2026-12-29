import { cookies } from "next/headers";
import { redirect } from "next/navigation";

import { AccountsHistory, type ManagedAccount } from "@/components/accounts-history";
import { ExcelImportForm } from "@/components/excel-import-form";
import { InvitationForm } from "@/components/invitation-form";
import { fetchBackend } from "@/lib/api";
import { errorMessage, readApiResponse } from "@/lib/api-response";
import type { components } from "@/lib/api-schema";
import { SESSION_COOKIE } from "@/lib/auth-shared";
import { getSession } from "@/lib/session";

const CREATION_DATE = new Intl.DateTimeFormat("fr-MA", {
  dateStyle: "short",
  timeStyle: "short",
  timeZone: "Africa/Casablanca",
});

const FILTER_DATE = new Intl.DateTimeFormat("sv-SE", {
  dateStyle: "short",
  timeZone: "Africa/Casablanca",
});

async function loadHistory(token: string) {
  try {
    const response = await fetchBackend("/admin/users", {}, token);
    const rows = await readApiResponse<components["schemas"]["AdminAccountResponse"][]>(response);
    const accounts: ManagedAccount[] = rows.map((account) => {
      const createdAt = new Date(account.created_at);
      return {
        ...account,
        createdAtLabel: CREATION_DATE.format(createdAt),
        createdDate: FILTER_DATE.format(createdAt),
      };
    });
    return { accounts, error: null };
  } catch (error) {
    return { accounts: [], error: errorMessage(error) };
  }
}

export default async function AdminAccountsPage({
  searchParams,
}: {
  searchParams: Promise<{ email?: string }>;
}) {
  const session = await getSession();
  const token = (await cookies()).get(SESSION_COOKIE)?.value;
  if (session?.role !== "admin" || !token) {
    redirect("/chat");
  }
  const { email } = await searchParams;
  const history = await loadHistory(token);

  return (
    <div className="mx-auto flex min-h-[calc(100dvh-3.5rem)] w-full max-w-6xl flex-col justify-center gap-[clamp(0.5rem,2dvh,1.25rem)] px-4 py-[clamp(0.5rem,2dvh,1.25rem)] sm:px-6">
      <h1 className="text-center text-2xl font-bold text-emsi sm:text-3xl">Comptes</h1>
      <InvitationForm isSuperAdmin={session.isSuperAdmin} initialEmail={email} />
      <ExcelImportForm />
      <AccountsHistory {...history} currentEmail={session.email} isSuperAdmin={session.isSuperAdmin} />
    </div>
  );
}
