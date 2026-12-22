"use client";

import { useActionState } from "react";
import Link from "next/link";

import { loginWithPassword } from "@/lib/auth-actions";

const INPUT_STYLE =
  "w-full rounded-xl border border-gray-300 bg-white px-3 py-2 text-sm outline-emsi";

export function LoginForm() {
  const [state, action, pending] = useActionState(loginWithPassword, {});

  return (
    <form action={action} className="auth-login-form flex flex-col gap-4">
      <div>
        <label htmlFor="login-email" className="mb-1 block text-sm font-semibold">
          Adresse académique
        </label>
        <input
          id="login-email"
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
      <div>
        <label htmlFor="login-password" className="mb-1 block text-sm font-semibold">
          Mot de passe
        </label>
        <input
          id="login-password"
          data-surface="inset"
          name="password"
          type="password"
          autoComplete="current-password"
          className={INPUT_STYLE}
          required
        />
      </div>
      <div className="text-center">
        <Link href="/forgot-password" className="text-sm font-semibold text-emsi underline">
          Mot de passe oublié ?
        </Link>
      </div>
      {state.error && (
        <p role="alert" className="text-sm text-red-700">{state.error}</p>
      )}
      <button
        type="submit"
        data-surface="primary"
        disabled={pending}
        className="w-full rounded-xl bg-emsi px-4 py-3 font-semibold text-white transition hover:bg-emsi-dark disabled:opacity-60"
      >
        {pending ? "Connexion en cours…" : "Se connecter"}
      </button>
    </form>
  );
}
