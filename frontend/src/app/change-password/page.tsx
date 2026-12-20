import { redirect } from "next/navigation";

import { AuthCard } from "@/components/auth-card";
import { ChangePasswordForm } from "@/components/change-password-form";
import { logout } from "@/lib/auth-actions";
import { getSession } from "@/lib/session";

export default async function ChangePasswordPage() {
  const session = await getSession();
  if (!session) {
    redirect("/login");
  }
  if (!session.mustChangePassword) {
    redirect("/chat");
  }

  return (
    <AuthCard>
      <h1 className="text-center text-2xl font-bold text-emsi sm:text-3xl">
        Choisir ton mot de passe
      </h1>
      <p className="mt-2 mb-6 text-center text-sm text-gray-700">
        Pour ta première connexion, remplace ton mot de passe provisoire.
      </p>
      <ChangePasswordForm />
      <form action={logout} className="mt-4 text-center">
        <button type="submit" className="text-sm font-semibold text-emsi underline">
          Se déconnecter
        </button>
      </form>
    </AuthCard>
  );
}
