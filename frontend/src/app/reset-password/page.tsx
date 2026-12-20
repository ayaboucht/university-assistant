import type { Metadata } from "next";
import Link from "next/link";

import { AuthCard } from "@/components/auth-card";
import { ResetPasswordForm } from "@/components/reset-password-form";

export const metadata: Metadata = {
  title: "Réinitialisation du mot de passe - Assistant EMSI",
  referrer: "no-referrer",
};

export default function ResetPasswordPage() {
  return (
    <AuthCard>
      <h1 className="text-center text-3xl font-bold text-emsi">Réinitialiser ton mot de passe</h1>
      <p className="mt-2 mb-6 text-center text-sm text-muted">
        Choisis un nouveau mot de passe pour accéder à ton compte.
      </p>
      <ResetPasswordForm />
      <p className="mt-4 text-center text-sm">
        <Link href="/forgot-password" className="font-semibold text-emsi underline">
          Demander un nouveau lien
        </Link>
      </p>
    </AuthCard>
  );
}
