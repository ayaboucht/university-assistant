import { ArrowLeft, KeyRound } from "lucide-react";
import Link from "next/link";

import { ChangePasswordForm } from "@/components/change-password-form";

export default function PersonalPasswordPage() {
  return (
    <div className="mx-auto w-full max-w-xl space-y-4 p-4 sm:p-8">
      <Link href="/profil" className="inline-flex items-center gap-2 text-sm font-semibold text-emsi-dark hover:underline">
        <ArrowLeft size={16} aria-hidden="true" />
        Retour au profil
      </Link>
      <section data-surface="panel" className="rounded-3xl border border-emerald-100 bg-white p-6 sm:p-8">
        <div className="mb-5 flex items-center gap-3">
          <span className="rounded-xl bg-emsi-light p-3 text-emsi-dark">
            <KeyRound size={21} aria-hidden="true" />
          </span>
          <h1 className="text-xl font-bold text-emsi-dark sm:text-2xl">Changer le mot de passe</h1>
        </div>
        <ChangePasswordForm mode="personal" />
      </section>
    </div>
  );
}
