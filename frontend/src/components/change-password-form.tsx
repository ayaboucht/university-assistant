"use client";

import { useActionState } from "react";

import { changePassword, changePersonalPassword, resetPassword } from "@/lib/auth-actions";

const PASSWORD_MIN_LENGTH = 8;
const PASSWORD_MAX_LENGTH = 128;
const INPUT_STYLE =
  "w-full rounded-xl border border-gray-300 bg-white px-3 py-2 text-sm outline-emsi";
const LABEL_STYLE = "mb-1 block text-sm font-semibold";

type PasswordMode = "first" | "personal" | "recovery";

export function ChangePasswordForm({
  mode = "first",
  resetToken,
}: {
  mode?: PasswordMode;
  resetToken?: string;
}) {
  const submit = mode === "personal" ? changePersonalPassword : mode === "recovery" ? resetPassword : changePassword;
  const [state, action, pending] = useActionState(submit, {});

  return (
    <form action={action} aria-busy={pending} className="space-y-4">
      {mode === "recovery" && <input type="hidden" name="reset_token" value={resetToken ?? ""} />}
      {mode === "personal" && (
        <div>
          <label htmlFor="current-password" className={LABEL_STYLE}>Mot de passe actuel</label>
          <input
            id="current-password"
            name="current_password"
            type="password"
            data-surface="inset"
            autoComplete="current-password"
            maxLength={PASSWORD_MAX_LENGTH}
            className={INPUT_STYLE}
            required
          />
        </div>
      )}
      <div>
        <label htmlFor="new-password" className={LABEL_STYLE}>Nouveau mot de passe</label>
        <input
          id="new-password"
          name="password"
          type="password"
          data-surface="inset"
          autoComplete="new-password"
          minLength={PASSWORD_MIN_LENGTH}
          maxLength={PASSWORD_MAX_LENGTH}
          aria-describedby="new-password-help"
          className={INPUT_STYLE}
          required
        />
        <p id="new-password-help" className="mt-1 text-xs text-muted">
          Au moins {PASSWORD_MIN_LENGTH} caractères.
        </p>
      </div>
      <div>
        <label htmlFor="confirm-password" className={LABEL_STYLE}>
          Confirmer le mot de passe
        </label>
        <input
          id="confirm-password"
          name="password_confirmation"
          type="password"
          data-surface="inset"
          autoComplete="new-password"
          minLength={PASSWORD_MIN_LENGTH}
          maxLength={PASSWORD_MAX_LENGTH}
          className={INPUT_STYLE}
          required
        />
      </div>
      {state.error && <p role="alert" className="text-sm text-red-700">{state.error}</p>}
      {state.success && (
        <p role="status" className="rounded-xl bg-emsi-light p-3 text-sm text-emsi-dark">
          Ton mot de passe a été modifié. Les anciennes sessions sont déconnectées.
        </p>
      )}
      <button
        type="submit"
        data-surface="primary"
        disabled={pending}
        className="w-full rounded-xl bg-emsi px-4 py-3 font-semibold text-white transition hover:bg-emsi-dark disabled:opacity-60"
      >
        {pending ? "Enregistrement…" : mode === "first" ? "Enregistrer et continuer" : "Enregistrer le mot de passe"}
      </button>
    </form>
  );
}
