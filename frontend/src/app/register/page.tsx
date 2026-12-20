import Link from "next/link";
import { redirect } from "next/navigation";

import { AuthCard } from "@/components/auth-card";
import { RegisterForm } from "@/components/register-form";
import { getSession } from "@/lib/session";

export default async function RegisterPage() {
  const session = await getSession();
  if (session) {
    redirect(session.mustChangePassword ? "/change-password" : "/chat");
  }

  return (
    <AuthCard>
      <h1 className="text-center text-3xl font-bold text-emsi">Demander un compte</h1>
      <p className="mt-2 mb-6 text-center text-sm text-muted">
        Envoie ta demande d’accès à l’administration avec ton adresse académique.
      </p>
      <RegisterForm />
      <p className="mt-4 text-center text-sm text-muted">
        Déjà un compte ?{" "}
        <Link href="/login" className="font-semibold text-emsi underline">
          Se connecter
        </Link>
      </p>
    </AuthCard>
  );
}
