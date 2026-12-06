import Link from "next/link";
import { redirect } from "next/navigation";

import { AuthCard } from "@/components/auth-card";
import { RegisterForm } from "@/components/register-form";
import { getSession } from "@/lib/session";

export default async function RegisterPage() {
  if (await getSession()) {
    redirect("/chat");
  }

  return (
    <AuthCard>
      <h1 className="text-center text-3xl font-bold text-emsi">Créer un compte</h1>
      <p className="mt-2 mb-6 text-center text-sm text-muted">
        Reçois un code sur ton adresse académique pour créer ton compte étudiant.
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
