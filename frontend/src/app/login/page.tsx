import Image from "next/image";
import { redirect } from "next/navigation";

import { getSession } from "@/lib/session";

const BACKGROUND = "var(--login-overlay), url('/images/login_bg.png')";
const LOGIN_ERRORS: Record<string, string> = {
  "microsoft-account": "Utilise un compte académique autorisé par l’EMSI.",
  "microsoft-login": "La connexion Microsoft a expiré ou a été interrompue. Réessaie.",
  "microsoft-unavailable": "La connexion Microsoft est indisponible. Vérifie la configuration de l’application EMSI.",
};

export default async function LoginPage({ searchParams }: PageProps<"/login">) {
  const session = await getSession();
  if (session) {
    redirect("/chat");
  }
  const { error } = await searchParams;
  const loginError =
    typeof error === "string" && Object.hasOwn(LOGIN_ERRORS, error)
      ? LOGIN_ERRORS[error]
      : undefined;

  return (
    <main
      className="relative flex min-h-screen flex-col bg-cover bg-center"
      style={{ backgroundImage: BACKGROUND }}
    >
      <header className="p-4">
        <Image
          src="/images/emsi_logo.png"
          alt="École Marocaine des Sciences de l’Ingénieur"
          width={170}
          height={50}
          className="h-12 w-auto"
          priority
        />
      </header>

      <div className="flex flex-1 items-center justify-center px-4 pb-16">
        <section className="w-full max-w-md rounded-3xl bg-white/95 p-10 shadow-2xl">
          <div className="mx-auto mb-4 flex h-16 w-16 items-center justify-center rounded-full bg-linear-to-br from-emsi to-emsi-dark shadow-lg">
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

          <h1 className="text-center text-3xl font-bold text-emsi">
            Assistant EMSI
          </h1>
          <p className="mt-2 mb-6 text-center text-muted">
            Ton assistant pour la vie universitaire
          </p>

          <form action="/auth/microsoft/login">
            <button
              type="submit"
              className="w-full rounded-xl bg-emsi px-4 py-3 font-semibold text-white transition hover:bg-emsi-dark"
            >
              Se connecter avec Microsoft
            </button>
          </form>
          <p className="mt-4 text-center text-sm text-muted">
            Réservé aux comptes académiques @emsi-edu.ma
          </p>

          {loginError && (
            <p role="alert" className="mt-4 text-center text-sm text-red-700">
              {loginError}
            </p>
          )}
        </section>
      </div>

      <footer className="absolute inset-x-0 bottom-4 text-center text-xs text-white/80">
        École Marocaine des Sciences de l’Ingénieur
      </footer>
    </main>
  );
}
