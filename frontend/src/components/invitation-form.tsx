"use client";

import { useActionState, useState } from "react";

import { ROLE_LABELS } from "@/lib/auth-shared";
import { createInvitation, promoteAccount } from "@/lib/invitation-actions";

const INPUT_STYLE =
  "block min-h-8 w-full rounded-xl border border-gray-300 bg-white px-3 py-1 text-sm outline-emsi";
const PANEL_STYLE =
  "flex min-w-0 flex-col gap-[clamp(0.375rem,1.25dvh,0.75rem)] rounded-2xl border border-emerald-100 bg-white p-[clamp(0.625rem,2dvh,1.25rem)]";
const FORM_STYLE = "flex flex-1 flex-col gap-[clamp(0.375rem,1.25dvh,0.75rem)]";

export function InvitationForm() {
  const [state, action, pending] = useActionState(createInvitation, {});
  const [dismissedCode, setDismissedCode] = useState<string | null>(null);
  const invitation = state.invitation?.code === dismissedCode ? undefined : state.invitation;

  if (invitation) {
    return (
      <section data-surface="panel" className={PANEL_STYLE}>
        <h2 className="font-semibold sm:text-lg">Invitation créée</h2>
        <p role="status" className="break-words text-sm">
          Invitation pour <strong>{invitation.email}</strong> ({ROLE_LABELS[invitation.role]}).
        </p>
        <div>
          <label htmlFor="invitation-code" className="mb-0.5 block text-sm font-semibold">
            Code à transmettre
          </label>
          <input
            id="invitation-code"
            data-surface="inset"
            readOnly
            value={invitation.code}
            onFocus={(event) => event.currentTarget.select()}
            className={`${INPUT_STYLE} font-mono`}
          />
        </div>
        <p className="text-xs text-muted">
          Utilisable une seule fois. Expire le{" "}
          <time dateTime={invitation.expires_at}>
            {new Date(invitation.expires_at).toLocaleDateString("fr-MA")}
          </time>.
        </p>
        <button
          type="button"
          className="mt-auto self-start rounded-xl border border-emsi px-3 py-1.5 text-sm font-semibold text-emsi hover:bg-emsi-light"
          onClick={() => setDismissedCode(invitation.code)}
        >
          Nouvelle invitation
        </button>
      </section>
    );
  }

  return (
    <section data-surface="panel" className={PANEL_STYLE}>
      <h2 className="font-semibold sm:text-lg">Inviter une personne</h2>
      <form action={action} className={FORM_STYLE}>
        <div>
          <label htmlFor="invite-email" className="mb-0.5 block text-sm font-semibold">
            Adresse académique
          </label>
          <input
            id="invite-email"
            data-surface="inset"
            name="email"
            type="email"
            defaultValue={state.email}
            className={INPUT_STYLE}
            required
          />
        </div>
        <div>
          <label htmlFor="invite-role" className="mb-0.5 block text-sm font-semibold">
            Rôle
          </label>
          <select
            id="invite-role"
            data-surface="inset"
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
          data-surface="primary"
          disabled={pending}
          className="mt-auto self-start rounded-xl bg-emsi px-3 py-1.5 text-sm font-semibold text-white hover:bg-emsi-dark disabled:opacity-60"
        >
          {pending ? "Création en cours…" : "Générer le code"}
        </button>
      </form>
    </section>
  );
}

export function PromotionForm() {
  const [state, action, pending] = useActionState(promoteAccount, {});

  return (
    <section data-surface="panel" className={PANEL_STYLE}>
      <h2 className="font-semibold sm:text-lg">Ajouter un admin déjà inscrit</h2>
      <form action={action} className={FORM_STYLE}>
        <div>
          <label htmlFor="promote-email" className="mb-0.5 block text-sm font-semibold">
            Adresse académique du compte
          </label>
          <input
            id="promote-email"
            data-surface="inset"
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
          className="mt-auto self-start rounded-xl border border-emsi px-3 py-1.5 text-start text-sm font-semibold text-emsi hover:bg-emsi-light disabled:opacity-60"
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
