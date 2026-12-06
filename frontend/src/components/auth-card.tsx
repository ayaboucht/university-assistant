import Image from "next/image";
import type { ReactNode } from "react";

const BACKGROUND = "var(--login-overlay), url('/images/login_bg.png')";

export function AuthCard({ children }: { children: ReactNode }) {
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
        <section data-surface="panel" className="w-full max-w-md rounded-3xl border border-white/70 bg-white p-6 sm:p-10">
          {children}
        </section>
      </div>

      <footer className="absolute inset-x-0 bottom-4 text-center text-xs text-white/80">
        École Marocaine des Sciences de l’Ingénieur
      </footer>
    </main>
  );
}
