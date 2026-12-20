"use client";

import { useActionState } from "react";

import { requestPasswordReset } from "@/lib/auth-actions";

export function ForgotPasswordForm() {
  const [state, action, pending] = useActionState(requestPasswordReset, {});

  return (
    <form action={action} aria-busy={pending} className="space-y-4">
      <div>
        <label htmlFor="recovery-email" className="mb-1 block text-sm font-semibold">
          Adresse académique
        </label>
        <input
          id="recovery-email"
          name="email"
          type="email"
          data-surface="inset"
          autoComplete="email"
          autoCapitalize="none"
          defaultValue={state.email}
          required
          className="w-full rounded-xl border border-gray-300 bg-white px-3 py-2 text-sm outline-emsi"
        />
      </div>
      {state.error && <p role="alert" className="text-sm text-red-700">{state.error}</p>}
      {state.sent && (
        <div role="status" className="space-y-2 rounded-xl bg-emsi-light p-3 text-sm text-emsi-dark">
          <p>
            Si un compte actif correspond à cette adresse, tu recevras un lien de récupération valable 30 minutes.
          </p>
          <p>
            Si le message est absent d’Outlook, consulte{" "}
            <a
              href="https://security.microsoft.com/quarantine"
              target="_blank"
              rel="noreferrer"
              className="font-semibold underline"
            >
              la quarantaine Microsoft
            </a>{" "}
            avec ton compte académique.
          </p>
        </div>
      )}
      <button
        type="submit"
        data-surface="primary"
        disabled={pending}
        className="w-full rounded-xl bg-emsi px-4 py-3 font-semibold text-white transition hover:bg-emsi-dark disabled:opacity-60"
      >
        {pending ? "Envoi en cours…" : "Envoyer le lien de récupération"}
      </button>
    </form>
  );
}
