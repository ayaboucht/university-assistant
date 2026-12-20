import { KeyRound } from "lucide-react";
import Link from "next/link";

import { SettingsPanel } from "@/components/settings-panel";

export default function SettingsPage() {
  return (
    <div className="mx-auto max-w-3xl space-y-6 p-8">
      <h1 className="text-3xl font-bold text-emsi">Paramètres</h1>
      <section data-surface="panel" className="rounded-3xl border border-emerald-100 bg-white p-6">
        <h2 className="text-lg font-bold">Sécurité</h2>
        <Link
          href="/profil/mot-de-passe"
          className="mt-4 inline-flex items-center gap-2 rounded-xl border border-emsi px-4 py-2 text-sm font-semibold text-emsi-dark hover:bg-emsi-light"
        >
          <KeyRound size={16} aria-hidden="true" />
          Changer le mot de passe
        </Link>
      </section>
      <SettingsPanel />
    </div>
  );
}
