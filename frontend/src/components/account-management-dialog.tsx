"use client";

import { Pencil, Power, Trash2 } from "lucide-react";
import { useEffect, useRef, useState, useTransition, type FormEvent } from "react";

import { deleteAccount, updateAccount } from "@/lib/account-actions";
import type { components } from "@/lib/api-schema";
import { ROLE_LABELS, type Role } from "@/lib/auth-shared";

export type AccountAction = "edit" | "toggle" | "delete";
type Account = components["schemas"]["AdminAccountResponse"];

export function AccountManagementDialog({
  account,
  action,
  onDismiss,
}: {
  account: Account;
  action: AccountAction;
  onDismiss: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [role, setRole] = useState(account.role);
  const [error, setError] = useState<string | null>(null);
  const [pending, startTransition] = useTransition();
  const isEdit = action === "edit";
  const isDelete = action === "delete";
  const activation = account.is_active ? "Désactiver" : "Réactiver";
  const heading = isEdit ? "Modifier le rôle" : isDelete ? "Supprimer le compte" : `${activation} le compte`;
  const Icon = isEdit ? Pencil : isDelete ? Trash2 : Power;
  const isDanger = isDelete || (action === "toggle" && account.is_active);

  useEffect(() => {
    dialog.current?.showModal();
  }, []);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending) return;
    setError(null);
    startTransition(async () => {
      const result = isDelete
        ? await deleteAccount(account.id)
        : await updateAccount(account.id, isEdit
          ? { role }
          : { is_active: !account.is_active });
      if (result.error) {
        setError(result.error);
      } else {
        onDismiss();
      }
    });
  }

  return (
    <dialog
      ref={dialog}
      data-surface="panel"
      aria-labelledby="account-dialog-title"
      onCancel={(event) => {
        event.preventDefault();
        if (!pending) onDismiss();
      }}
      className="m-auto w-[calc(100%-2rem)] max-w-md rounded-2xl border border-emerald-100 bg-white p-5 text-foreground backdrop:bg-slate-950/45"
    >
      <form onSubmit={submit} className="space-y-4">
        <div className="flex items-center gap-3">
          <span className={`rounded-xl p-2 ${isDanger ? "bg-red-50 text-red-700" : "bg-emsi-light text-emsi-dark"}`}>
            <Icon size={18} aria-hidden="true" />
          </span>
          <h2 id="account-dialog-title" className="text-lg font-bold">{heading}</h2>
        </div>
        <p className="break-all text-sm font-semibold">{account.email}</p>
        {isEdit ? (
          <label className="block text-sm font-semibold">
            Nouveau rôle
            <select
              value={role}
              onChange={(event) => setRole(event.target.value as Role)}
              data-surface="inset"
              className="mt-1 w-full rounded-xl border border-emerald-200 bg-white px-3 py-2 font-normal outline-emsi"
            >
              <option value="student">{ROLE_LABELS.student}</option>
              <option value="admin">{ROLE_LABELS.admin}</option>
            </select>
          </label>
        ) : (
          <p className="text-sm text-muted">
            {isDelete
              ? "Le compte, ses conversations et ses messages seront définitivement supprimés."
              : account.is_active
                ? "Ce compte ne pourra plus accéder à l’application tant qu’il sera désactivé."
                : "Ce compte pourra à nouveau se connecter à l’application."}
          </p>
        )}
        {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
        <div className="flex flex-wrap justify-end gap-2">
          <button type="button" disabled={pending} onClick={onDismiss} className="rounded-xl px-3 py-2 text-sm font-semibold hover:bg-gray-100">
            Annuler
          </button>
          <button
            type="submit"
            data-surface={isDanger ? undefined : "primary"}
            disabled={pending || (isEdit && role === account.role)}
            className={`rounded-xl px-4 py-2 text-sm font-semibold text-white transition disabled:opacity-50 ${isDanger ? "bg-red-700 hover:bg-red-800" : "bg-emsi hover:bg-emsi-dark"}`}
          >
            {pending ? "En cours…" : isEdit ? "Enregistrer" : isDelete ? "Supprimer" : activation}
          </button>
        </div>
      </form>
    </dialog>
  );
}
