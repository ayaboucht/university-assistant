import Link from "next/link";

import { AuthCard } from "@/components/auth-card";
import { ForgotPasswordForm } from "@/components/forgot-password-form";

export default function ForgotPasswordPage() {
  return (
    <AuthCard>
      <h1 className="text-center text-3xl font-bold text-emsi">Mot de passe oublié ?</h1>
      <p className="mt-2 mb-6 text-center text-sm text-muted">
        Saisis ton adresse académique pour recevoir un lien de récupération.
      </p>
      <ForgotPasswordForm />
      <p className="mt-4 text-center text-sm">
        <Link href="/login" className="font-semibold text-emsi underline">
          Retour à la connexion
        </Link>
      </p>
    </AuthCard>
  );
}
