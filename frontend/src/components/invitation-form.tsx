"use client";

import { useActionState } from "react";

import { ROLE_LABELS } from "@/lib/auth-shared";
import { createInvitation } from "@/lib/invitation-actions";

const INPUT_STYLE =
  "block min-h-9 w-full rounded-xl border border-gray-300 bg-white px-3 py-1.5 text-sm outline-emsi";
const PANEL_STYLE =
  "flex min-w-0 flex-col gap-3 rounded-2xl border border-emerald-100 bg-white p-[clamp(0.75rem,2dvh,1.25rem)]";

export function InvitationForm({
  isSuperAdmin,
  initialEmail,
}: {
  isSuperAdmin: boolean;
  initialEmail?: string;
}) {
  const [state, action, pending] = useActionState(createInvitation, {});

  return (
    <section data-surface="panel" className={PANEL_STYLE}>
      <h2 className="font-semibold sm:text-lg">Inviter une personne</h2>
      <form action={action} className="grid items-end gap-3 sm:grid-cols-[minmax(0,1fr)_minmax(0,1.6fr)_auto]">
        <div className="min-w-0">
          <label htmlFor="invite-role" className="mb-1 block text-sm font-semibold">
            Rôle
          </label>
          <select
            id="invite-role"
            data-surface="inset"
            name="role"
            defaultValue={state.role ?? (isSuperAdmin ? "" : "student")}
            className={INPUT_STYLE}
            required
          >
            {isSuperAdmin && <option value="" disabled>Choisir le rôle</option>}
            <option value="student">{ROLE_LABELS.student}</option>
            {isSuperAdmin && <option value="admin">{ROLE_LABELS.admin}</option>}
          </select>
        </div>
        <div className="min-w-0">
          <label htmlFor="invite-email" className="mb-1 block text-sm font-semibold">
            Adresse académique
          </label>
          <input
            key={initialEmail ?? ""}
            id="invite-email"
            data-surface="inset"
            name="email"
            type="email"
            defaultValue={state.email ?? initialEmail ?? ""}
            className={INPUT_STYLE}
            required
          />
        </div>
        <button
          type="submit"
          data-surface="primary"
          disabled={pending}
          className="min-h-9 rounded-xl bg-emsi px-3 py-1.5 text-sm font-semibold text-white hover:bg-emsi-dark disabled:opacity-60"
        >
          {pending ? "Envoi en cours…" : "Envoyer les coordonnées"}
        </button>
        {state.error && <p role="alert" className="text-sm text-red-700 sm:col-span-3">{state.error}</p>}
      </form>
      {state.invitedEmail && state.invitedRole && (
        <p role="status" className="break-words text-sm text-emsi-dark">
          Compte {ROLE_LABELS[state.invitedRole].toLowerCase()} créé. Les identifiants ont été envoyés à <strong>{state.invitedEmail}</strong>.
        </p>
      )}
    </section>
  );
}
