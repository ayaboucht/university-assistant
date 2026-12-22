import Link from "next/link";
import { redirect } from "next/navigation";

import { AuthCard } from "@/components/auth-card";
import { LoginForm } from "@/components/login-form";
import { getSession } from "@/lib/session";

const LOGIN_ERRORS: Record<string, string> = {
  "microsoft-account": "Utilise un compte académique autorisé par l’EMSI.",
  "microsoft-login": "La connexion Microsoft a expiré ou a été interrompue. Réessaie.",
  "microsoft-unavailable": "La connexion Microsoft est indisponible. Vérifie la configuration de l’application EMSI.",
};

export default async function LoginPage({ searchParams }: PageProps<"/login">) {
  const session = await getSession();
  if (session) {
    redirect(session.mustChangePassword ? "/change-password" : "/chat");
  }
  const { error, reset } = await searchParams;
  const loginError =
    typeof error === "string" && Object.hasOwn(LOGIN_ERRORS, error)
      ? LOGIN_ERRORS[error]
      : undefined;

  return (
    <AuthCard>
      <div data-surface="tile" className="auth-login-icon mx-auto mb-4 flex h-16 w-16 items-center justify-center rounded-full bg-linear-to-br from-emsi to-emsi-dark">
        <svg
          width="30"
          height="30"
          viewBox="0 0 24 24"
          fill="none"
          stroke="#ffffff"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
          aria-hidden="true"
        >
          <path d="M22 10 12 5 2 10l10 5 10-5z" />
          <path d="M6 12v5c3 2 9 2 12 0v-5" />
          <path d="M22 10v6" />
        </svg>
      </div>
      <h1 className="text-center text-3xl font-bold text-emsi">Assistant EMSI</h1>
      <p className="auth-login-subtitle mt-2 mb-6 text-center text-muted">
        Ton assistant pour la vie universitaire
      </p>
      {reset === "success" && (
        <p role="status" className="mb-4 rounded-xl bg-emsi-light p-3 text-sm text-emsi-dark">
          Mot de passe réinitialisé. Connecte-toi avec ton nouveau mot de passe.
        </p>
      )}
      <LoginForm />
      <p className="mt-4 text-center text-sm text-muted">
        Pas encore de compte ?{" "}
        <Link href="/register" className="font-semibold text-emsi underline">
          Demander un compte
        </Link>
      </p>
      {loginError && (
        <p role="alert" className="mt-4 text-center text-sm text-red-700">
          {loginError}
        </p>
      )}
    </AuthCard>
  );
}
