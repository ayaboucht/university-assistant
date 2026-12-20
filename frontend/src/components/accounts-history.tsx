"use client";

import { ArrowDown, ArrowUp, Pencil, Power, RefreshCw, RotateCcw, Search, ShieldCheck, Trash2 } from "lucide-react";
import { useRouter } from "next/navigation";
import { useActionState, useState, useTransition } from "react";

import { AccountManagementDialog, type AccountAction } from "@/components/account-management-dialog";
import type { components } from "@/lib/api-schema";
import { displayRole, ROLE_LABELS, type DisplayRole } from "@/lib/auth-shared";
import { resendInvitation } from "@/lib/invitation-actions";

export type ManagedAccount = components["schemas"]["AdminAccountResponse"] & {
  createdAtLabel: string;
  createdDate: string;
};
type AccountStatus = "active" | "pending" | "inactive";
type AccountScope = "invited" | "all";

const STATUS_LABELS: Record<AccountStatus, string> = {
  active: "Actif",
  pending: "En attente",
  inactive: "Désactivé",
};

const STATUS_STYLES: Record<AccountStatus, string> = {
  active: "bg-emerald-100 text-emerald-800",
  pending: "bg-amber-100 text-amber-800",
  inactive: "bg-slate-100 text-slate-700",
};

const FILTER_STYLE = "h-9 min-w-0 w-full rounded-lg border border-gray-200 bg-white px-2.5 text-sm outline-emsi";
const ACTION_STYLE = "rounded-lg p-1.5 text-emsi-dark hover:bg-emsi-light disabled:cursor-not-allowed disabled:opacity-35";

function accountStatus(account: ManagedAccount): AccountStatus {
  if (!account.is_active) return "inactive";
  return account.must_change_password ? "pending" : "active";
}

function ResendCredentials({ email }: { email: string }) {
  const [state, action, pending] = useActionState(resendInvitation, {});

  return (
    <form action={action} className="flex flex-col items-start gap-1">
      <input type="hidden" name="email" value={email} />
      <button
        type="submit"
        disabled={pending}
        className="rounded-lg border border-emsi px-2.5 py-1 text-xs font-semibold text-emsi-dark hover:bg-emsi-light disabled:opacity-50"
        aria-label={"Renvoyer les identifiants à " + email}
      >
        {pending ? "Envoi…" : "Renvoyer"}
      </button>
      {state.invitedEmail && (
        <p role="status" className="text-xs text-emsi-dark">Identifiants renvoyés.</p>
      )}
      {state.error && <p role="alert" className="text-xs text-red-700">{state.error}</p>}
    </form>
  );
}

export function AccountsHistory({
  accounts,
  error,
  currentEmail,
  isSuperAdmin,
}: {
  accounts: ManagedAccount[];
  error: string | null;
  currentEmail: string;
  isSuperAdmin: boolean;
}) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const [scope, setScope] = useState<AccountScope>("all");
  const [search, setSearch] = useState("");
  const [role, setRole] = useState<DisplayRole | "all">("all");
  const [status, setStatus] = useState<AccountStatus | "all">("all");
  const [date, setDate] = useState("");
  const [newestFirst, setNewestFirst] = useState(true);
  const [dialog, setDialog] = useState<{ account: ManagedAccount; action: AccountAction } | null>(null);

  const scopedAccounts = scope === "invited"
    ? accounts.filter((account) => account.created_by_invitation)
    : accounts;
  const query = search.trim().toLowerCase();
  const filteredAccounts = scopedAccounts.filter((account) =>
    account.email.toLowerCase().includes(query) &&
    (role === "all" || displayRole(account.role, account.is_super_admin) === role) &&
    (status === "all" || accountStatus(account) === status) &&
    (!date || account.createdDate === date)
  ).sort((first, second) => {
    const difference = Date.parse(second.created_at) - Date.parse(first.created_at);
    const byDate = newestFirst ? difference : -difference;
    if (byDate) return byDate;
    return first.id < second.id ? -1 : first.id > second.id ? 1 : 0;
  });

  const total = scopedAccounts.length;
  const count = filteredAccounts.length;
  const countLabel = count === 1 ? "1 compte" : count + " comptes";
  const displayedCount = count < total
    ? countLabel + " sur " + total
    : scope === "invited" ? countLabel + (count === 1 ? " créé" : " créés") : countLabel;
  const filtersActive = scope !== "all" || Boolean(query || date) ||
    role !== "all" || status !== "all" || !newestFirst;

  function resetFilters() {
    setScope("all");
    setSearch("");
    setRole("all");
    setStatus("all");
    setDate("");
    setNewestFirst(true);
  }

  return (
    <section
      aria-labelledby="account-history-title"
      aria-busy={pending}
      data-surface="panel"
      className="min-w-0 overflow-hidden rounded-2xl border border-emerald-100 bg-white"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-3">
        <div>
          <h2 id="account-history-title" className="font-semibold sm:text-lg">
            {scope === "invited" ? "Comptes créés sur invitation" : "Tous les comptes académiques"}
          </h2>
          {!error && (
            <p role="status" className="text-sm text-muted">
              {displayedCount}
            </p>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-1">
          {filtersActive && (
            <button
              type="button"
              onClick={resetFilters}
              className="inline-flex items-center gap-1.5 rounded-lg px-2 py-1.5 text-sm font-semibold text-muted hover:bg-emsi-light"
            >
              <RotateCcw size={14} aria-hidden="true" />
              Réinitialiser
            </button>
          )}
          <button
            type="button"
            disabled={pending}
            onClick={() => startTransition(() => router.refresh())}
            className="inline-flex items-center gap-1.5 rounded-lg px-2 py-1.5 text-sm font-semibold text-emsi-dark hover:bg-emsi-light disabled:opacity-50"
          >
            <RefreshCw size={15} aria-hidden="true" />
            Actualiser
          </button>
        </div>
      </div>

      {!error && (
        <div className="grid grid-cols-2 gap-2 border-t border-emerald-100/80 bg-emsi-light/25 px-4 py-3 sm:grid-cols-3 xl:grid-cols-5">
          <label className="col-span-2 min-w-0 text-xs font-semibold sm:col-span-2 xl:col-span-1">
            Rechercher
            <div className="relative mt-1">
              <Search size={14} aria-hidden="true" className="pointer-events-none absolute top-1/2 left-2.5 -translate-y-1/2 text-muted" />
              <input
                type="search"
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder="Adresse e-mail"
                data-surface="inset"
                className={FILTER_STYLE + " pl-8"}
              />
            </div>
          </label>
          <label className="min-w-0 text-xs font-semibold">
            Origine
            <select value={scope} onChange={(event) => setScope(event.target.value as AccountScope)} className={FILTER_STYLE + " mt-1"}>
              <option value="all">Tous les comptes</option>
              <option value="invited">Sur invitation</option>
            </select>
          </label>
          <label className="min-w-0 text-xs font-semibold">
            Rôle
            <select value={role} onChange={(event) => setRole(event.target.value as DisplayRole | "all")} className={FILTER_STYLE + " mt-1"}>
              <option value="all">Tous les rôles</option>
              <option value="student">Étudiant</option>
              <option value="admin">Administrateur</option>
              <option value="super_admin">Super administrateur</option>
            </select>
          </label>
          <label className="min-w-0 text-xs font-semibold">
            Statut
            <select value={status} onChange={(event) => setStatus(event.target.value as AccountStatus | "all")} className={FILTER_STYLE + " mt-1"}>
              <option value="all">Tous les statuts</option>
              <option value="active">Actif</option>
              <option value="pending">En attente</option>
              <option value="inactive">Désactivé</option>
            </select>
          </label>
          <label className="min-w-0 text-xs font-semibold">
            Créé le
            <input type="date" value={date} onChange={(event) => setDate(event.target.value)} className={FILTER_STYLE + " mt-1"} />
          </label>
        </div>
      )}

      {error ? (
        <p role="alert" className="border-t border-emerald-100 px-4 py-3 text-sm text-red-700">
          {error}
        </p>
      ) : count === 0 ? (
        <p className="border-t border-emerald-100 px-4 py-4 text-center text-sm text-muted">
          {total === 0 ? "Aucun compte dans cette liste." : "Aucun compte ne correspond aux filtres."}
        </p>
      ) : (
        <div className="max-h-60 overflow-auto border-t border-emerald-100" data-scroll-region="accounts">
          <table className="w-full min-w-[48rem] text-left text-sm">
            <thead className="sticky top-0 z-10 bg-emsi-light text-emsi-dark">
              <tr>
                <th scope="col" className="px-4 py-2">Adresse académique</th>
                <th scope="col" className="px-3 py-2">Rôle</th>
                <th scope="col" className="px-3 py-2">Statut</th>
                <th scope="col" aria-sort={newestFirst ? "descending" : "ascending"} className="px-3 py-2">
                  <button
                    type="button"
                    onClick={() => setNewestFirst(!newestFirst)}
                    className="inline-flex items-center gap-1 whitespace-nowrap hover:underline"
                    title="Trier par date de création"
                  >
                    Créé le (Maroc)
                    {newestFirst ? <ArrowDown size={13} aria-hidden="true" /> : <ArrowUp size={13} aria-hidden="true" />}
                  </button>
                </th>
                <th scope="col" className="px-3 py-2">Coordonnées</th>
                <th scope="col" className="px-3 py-2">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-emerald-100">
              {filteredAccounts.map((account) => {
                const current = account.email.toLowerCase() === currentEmail.toLowerCase();
                const accountState = accountStatus(account);
                const canManage = !current && !account.is_super_admin &&
                  (isSuperAdmin || account.role === "student");
                const accountRole = displayRole(account.role, account.is_super_admin);
                return (
                  <tr key={account.id} className="hover:bg-emsi-light/30">
                    <td className="px-4 py-2 break-all">
                      {account.email}
                      {current && <span className="ml-1 text-xs text-muted">(toi)</span>}
                    </td>
                    <td className="px-3 py-2 whitespace-nowrap">
                      {account.is_super_admin ? (
                        <span className="inline-flex items-center gap-1 rounded-full bg-emsi-light px-2 py-1 text-xs font-semibold text-emsi-dark">
                          <ShieldCheck size={13} aria-hidden="true" />
                          {ROLE_LABELS[accountRole]}
                        </span>
                      ) : ROLE_LABELS[accountRole]}
                    </td>
                    <td className="px-3 py-2 whitespace-nowrap">
                      <span className={"inline-flex rounded-full px-2 py-1 text-xs font-semibold " + STATUS_STYLES[accountState]}>
                        {STATUS_LABELS[accountState]}
                      </span>
                    </td>
                    <td className="px-3 py-2 whitespace-nowrap">
                      <time dateTime={account.created_at}>{account.createdAtLabel}</time>
                    </td>
                    <td className="px-3 py-2">
                      {account.can_resend_credentials && canManage
                        ? <ResendCredentials email={account.email} />
                        : <span className="text-xs text-muted">—</span>}
                    </td>
                    <td className="px-3 py-2">
                      {canManage ? <div className="flex items-center gap-1">
                        {isSuperAdmin && (
                        <button
                          type="button"
                          onClick={() => setDialog({ account, action: "edit" })}
                          aria-label={"Modifier le rôle de " + account.email}
                          title="Modifier le rôle"
                          className={ACTION_STYLE}
                        >
                          <Pencil size={15} aria-hidden="true" />
                        </button>
                        )}
                        <button
                          type="button"
                          onClick={() => setDialog({ account, action: "toggle" })}
                          aria-label={(account.is_active ? "Désactiver " : "Réactiver ") + account.email}
                          title={account.is_active ? "Désactiver le compte" : "Réactiver le compte"}
                          className={ACTION_STYLE}
                        >
                          <Power size={15} aria-hidden="true" />
                        </button>
                        <button
                          type="button"
                          onClick={() => setDialog({ account, action: "delete" })}
                          aria-label={"Supprimer " + account.email}
                          title="Supprimer le compte"
                          className="rounded-lg p-1.5 text-red-700 hover:bg-red-50 disabled:cursor-not-allowed disabled:opacity-35"
                        >
                          <Trash2 size={15} aria-hidden="true" />
                        </button>
                      </div> : <span className="text-xs font-medium text-muted">Compte protégé</span>}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      {dialog && (
        <AccountManagementDialog
          key={dialog.account.id + dialog.action}
          account={dialog.account}
          action={dialog.action}
          onDismiss={() => setDialog(null)}
        />
      )}
    </section>
  );
}
