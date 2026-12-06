"use client";

import { useActionState, useState } from "react";

import { registerAccount } from "@/lib/auth-actions";

const PASSWORD_MIN_LENGTH = 8;
const PASSWORD_MAX_LENGTH = 128;
const INPUT_STYLE =
  "w-full rounded-xl border border-gray-300 bg-white px-3 py-2 text-sm outline-emsi";
const LABEL_STYLE = "mb-1 block text-sm font-semibold";

export function RegisterForm() {
  const [state, action, pending] = useActionState(registerAccount, {});
  const [hasCode, setHasCode] = useState(false);
  const showCodeFields = state.sent || hasCode || state.enteringCode;

  return (
    <form action={action} aria-busy={pending} className="space-y-4">
      <div>
        <label htmlFor="register-email" className={LABEL_STYLE}>Adresse académique</label>
        <input
          id="register-email"
          data-surface="inset"
          name="email"
          type="email"
          autoComplete="username"
          autoCapitalize="none"
          defaultValue={state.email}
          className={INPUT_STYLE}
          required
        />
      </div>
      {state.sent && (
        <p role="status" className="text-sm text-muted">
          Si cette adresse peut être inscrite, tu recevras un code valable 15 minutes.
          Vérifie aussi les courriers indésirables.
        </p>
      )}
      {showCodeFields ? (
        <>
          <div>
            <label htmlFor="register-code" className={LABEL_STYLE}>Code reçu</label>
            <input
              id="register-code"
              data-surface="inset"
              name="code"
              type="password"
              autoComplete="one-time-code"
              spellCheck={false}
              className={INPUT_STYLE}
              required
            />
          </div>
          <div>
            <label htmlFor="register-password" className={LABEL_STYLE}>Mot de passe</label>
            <input
              id="register-password"
              data-surface="inset"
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
              data-surface="inset"
              name="password_confirmation"
              type="password"
              autoComplete="new-password"
              className={INPUT_STYLE}
              required
            />
          </div>
          <button
            type="submit"
            data-surface="primary"
            disabled={pending}
            className="w-full rounded-xl bg-emsi px-4 py-3 font-semibold text-white transition hover:bg-emsi-dark disabled:opacity-60"
          >
            Créer mon compte
          </button>
        </>
      ) : null}
      <button
        type="submit"
        name="intent"
        value="send-code"
        formNoValidate
        disabled={pending}
        className="w-full rounded-xl border border-emsi px-4 py-2 font-semibold text-emsi transition hover:bg-emsi-light disabled:opacity-60"
      >
        {state.sent ? "Renvoyer le code par e-mail" : "Envoyer un code par e-mail"}
      </button>
      {state.error && <p role="alert" className="text-sm text-red-700">{state.error}</p>}
      {!showCodeFields && (
        <button
          type="button"
          className="mx-auto block text-sm font-semibold text-emsi underline"
          onClick={() => setHasCode(true)}
        >
          J’ai déjà un code
        </button>
      )}
    </form>
  );
}
