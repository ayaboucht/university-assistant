import { redirect } from "next/navigation";

import { InvitationForm, PromotionForm } from "@/components/invitation-form";
import { getSession } from "@/lib/session";

export default async function AdminAccountsPage() {
  const session = await getSession();
  if (session?.role !== "admin") {
    redirect("/chat");
  }

  return (
    <div className="mx-auto max-w-4xl space-y-6 p-6 sm:p-8">
      <h1 className="text-3xl font-bold text-emsi">Comptes</h1>
      <InvitationForm />
      <PromotionForm />
    </div>
  );
}
