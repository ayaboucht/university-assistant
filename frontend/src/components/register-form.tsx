"use client";

import { useActionState } from "react";

import { requestAccount } from "@/lib/auth-actions";

export function RegisterForm() {
  const [state, action, pending] = useActionState(requestAccount, {});

  return (
    <form action={action} aria-busy={pending} className="space-y-4">
      <div>
        <label htmlFor="register-email" className="mb-1 block text-sm font-semibold">
          Adresse académique
        </label>
        <input
          id="register-email"
          data-surface="inset"
          name="email"
          type="email"
          autoComplete="email"
          autoCapitalize="none"
          defaultValue={state.email}
          className="w-full rounded-xl border border-gray-300 bg-white px-3 py-2 text-sm outline-emsi"
          required
        />
      </div>
      {state.error && <p role="alert" className="text-sm text-red-700">{state.error}</p>}
      {state.sent && (
        <p role="status" className="rounded-xl bg-emsi-light p-3 text-sm text-emsi-dark">
          Demande prise en compte. Après validation par l’administration,
          tu recevras tes identifiants dans ta boîte académique Outlook.{" "}
          Si le message est absent, consulte{" "}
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
      )}
      <button
        type="submit"
        data-surface="primary"
        disabled={pending}
        className="w-full rounded-xl bg-emsi px-4 py-3 font-semibold text-white transition hover:bg-emsi-dark disabled:opacity-60"
      >
        {pending ? "Envoi en cours…" : "Envoyer ma demande"}
      </button>
    </form>
  );
}
