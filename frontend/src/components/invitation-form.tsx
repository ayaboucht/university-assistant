"use client";

import { useActionState } from "react";

import { ROLE_LABELS } from "@/lib/auth-shared";
import { createInvitation, promoteAccount } from "@/lib/invitation-actions";

const INPUT_STYLE =
  "w-full rounded-xl border border-gray-300 bg-white px-3 py-2 text-sm outline-emsi";

export function InvitationForm() {
  const [state, action, pending] = useActionState(createInvitation, {});
  const invitation = state.invitation;

  return (
    <section className="max-w-lg space-y-4 rounded-2xl border border-emerald-100 bg-white p-5">
      <h2 className="text-lg font-semibold">Inviter une personne</h2>
      <form action={action} className="space-y-4">
        <div>
          <label htmlFor="invite-email" className="mb-1 block text-sm font-semibold">
            Adresse académique
          </label>
          <input
            id="invite-email"
            name="email"
            type="email"
            defaultValue={state.email}
            className={INPUT_STYLE}
            required
          />
        </div>
        <div>
          <label htmlFor="invite-role" className="mb-1 block text-sm font-semibold">
            Rôle
          </label>
          <select
            id="invite-role"
            name="role"
            defaultValue={state.role ?? "student"}
            className={INPUT_STYLE}
          >
            <option value="student">{ROLE_LABELS.student}</option>
            <option value="admin">{ROLE_LABELS.admin}</option>
          </select>
        </div>
        {state.error && <p role="alert" className="text-sm text-red-700">{state.error}</p>}
        <button
          type="submit"
          disabled={pending}
          className="rounded-xl bg-emsi px-4 py-2 font-semibold text-white hover:bg-emsi-dark disabled:opacity-60"
        >
          {pending ? "Création en cours…" : "Générer le code"}
        </button>
      </form>
      {invitation && (
        <div className="space-y-2 rounded-xl border border-emerald-200 bg-emsi-light p-4">
          <p role="status" className="break-words text-sm">
            Invitation pour <strong>{invitation.email}</strong> ({ROLE_LABELS[invitation.role]}).
          </p>
          <label htmlFor="invitation-code" className="block text-sm font-semibold">
            Code à transmettre
          </label>
          <input
            id="invitation-code"
            readOnly
            value={invitation.code}
            onFocus={(event) => event.currentTarget.select()}
            className={`${INPUT_STYLE} font-mono`}
          />
          <p className="text-xs text-muted">
            Utilisable une seule fois. Expire le{" "}
            <time dateTime={invitation.expires_at}>
              {new Date(invitation.expires_at).toLocaleDateString("fr-MA")}
            </time>.
          </p>
        </div>
      )}
    </section>
  );
}

export function PromotionForm() {
  const [state, action, pending] = useActionState(promoteAccount, {});

  return (
    <section className="max-w-lg space-y-4 rounded-2xl border border-emerald-100 bg-white p-5">
      <h2 className="text-lg font-semibold">Ajouter un admin déjà inscrit</h2>
      <form action={action} className="space-y-4">
        <div>
          <label htmlFor="promote-email" className="mb-1 block text-sm font-semibold">
            Adresse académique du compte
          </label>
          <input
            id="promote-email"
            name="email"
            type="email"
            defaultValue={state.email}
            className={INPUT_STYLE}
            required
          />
        </div>
        {state.error && <p role="alert" className="text-sm text-red-700">{state.error}</p>}
        <button
          type="submit"
          disabled={pending}
          className="rounded-xl border border-emsi px-4 py-2 font-semibold text-emsi hover:bg-emsi-light disabled:opacity-60"
        >
          {pending ? "Enregistrement…" : "Donner le rôle administrateur"}
        </button>
      </form>
      {state.promotedEmail && (
        <p role="status" className="break-words text-sm">
          Le compte <strong>{state.promotedEmail}</strong> a le rôle Administrateur.
        </p>
      )}
    </section>
  );
}
