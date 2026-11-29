import Image from "next/image";
import { redirect } from "next/navigation";

import { loginAsDev } from "@/lib/auth-actions";
import { getSession } from "@/lib/session";

const BACKGROUND = "var(--login-overlay), url('/images/login_bg.png')";
const DEV_BUTTON_STYLE =
  "w-full rounded-lg border border-gray-300 px-3 py-2 text-sm text-muted transition hover:border-emsi hover:text-emsi";

export default async function LoginPage() {
  const session = await getSession();
  if (session) {
    redirect("/chat");
  }
  const devLoginEnabled = process.env.DEV_LOGIN === "true";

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

          <button
            type="button"
            className="w-full rounded-xl bg-emsi px-4 py-3 font-semibold text-white transition hover:bg-emsi-dark"
          >
            Se connecter avec Microsoft
          </button>
          <p className="mt-4 text-center text-sm text-muted">
            Réservé aux comptes académiques @emsi-edu.ma
          </p>

          {devLoginEnabled && (
            <div className="mt-6 border-t border-gray-200 pt-4">
              <p className="mb-2 text-center text-xs text-muted">
                Mode développement
              </p>
              <div className="grid grid-cols-2 gap-2">
                <form action={loginAsDev.bind(null, "student")}>
                  <button type="submit" className={DEV_BUTTON_STYLE}>
                    Étudiant
                  </button>
                </form>
                <form action={loginAsDev.bind(null, "admin")}>
                  <button type="submit" className={DEV_BUTTON_STYLE}>
                    Admin
                  </button>
                </form>
              </div>
            </div>
          )}
        </section>
      </div>

      <footer className="absolute inset-x-0 bottom-4 text-center text-xs text-white/80">
        École Marocaine des Sciences de l’Ingénieur
      </footer>
    </main>
  );
}