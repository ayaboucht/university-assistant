"use client";

import { useActionState } from "react";

import { registerWithInvitation } from "@/lib/auth-actions";

const PASSWORD_MIN_LENGTH = 8;
const PASSWORD_MAX_LENGTH = 128;
const INPUT_STYLE =
  "w-full rounded-xl border border-gray-300 bg-white px-3 py-2 text-sm outline-emsi";
const LABEL_STYLE = "mb-1 block text-sm font-semibold";

export function RegisterForm() {
  const [state, action, pending] = useActionState(registerWithInvitation, {});

  return (
    <form action={action} className="space-y-4">
      <div>
        <label htmlFor="register-email" className={LABEL_STYLE}>Adresse académique</label>
        <input
          id="register-email"
          name="email"
          type="email"
          autoComplete="username"
          autoCapitalize="none"
          defaultValue={state.email}
          className={INPUT_STYLE}
          required
        />
      </div>
      <div>
        <label htmlFor="register-code" className={LABEL_STYLE}>Code d’invitation</label>
        <input
          id="register-code"
          name="code"
          type="password"
          autoComplete="off"
          spellCheck={false}
          className={INPUT_STYLE}
          required
        />
      </div>
      <div>
        <label htmlFor="register-password" className={LABEL_STYLE}>Mot de passe</label>
        <input
          id="register-password"
          name="password"
          type="password"
          autoComplete="new-password"
          minLength={PASSWORD_MIN_LENGTH}
          maxLength={PASSWORD_MAX_LENGTH}
          aria-describedby="register-password-help"
          className={INPUT_STYLE}
          required
        />
        <p id="register-password-help" className="mt-1 text-xs text-muted">
          Au moins {PASSWORD_MIN_LENGTH} caractères.
        </p>
      </div>
      <div>
        <label htmlFor="register-confirmation" className={LABEL_STYLE}>
          Confirmer le mot de passe
        </label>
        <input
          id="register-confirmation"
          name="password_confirmation"
          type="password"
          autoComplete="new-password"
          className={INPUT_STYLE}
          required
        />
      </div>
      {state.error && <p role="alert" className="text-sm text-red-700">{state.error}</p>}
      <button
        type="submit"
        disabled={pending}
        className="w-full rounded-xl bg-emsi px-4 py-3 font-semibold text-white transition hover:bg-emsi-dark disabled:opacity-60"
      >
        {pending ? "Création en cours…" : "Créer mon compte"}
      </button>
    </form>
  );
}
