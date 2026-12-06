import { redirect } from "next/navigation";

import { InvitationForm, PromotionForm } from "@/components/invitation-form";
import { getSession } from "@/lib/session";

export default async function AdminAccountsPage() {
  const session = await getSession();
  if (session?.role !== "admin") {
    redirect("/chat");
  }

  return (
    <div className="mx-auto flex min-h-[calc(100dvh-3.5rem)] w-full max-w-4xl flex-col justify-center gap-[clamp(0.5rem,2dvh,1.25rem)] px-4 py-[clamp(0.5rem,2dvh,1.25rem)] sm:px-6">
      <h1 className="text-center text-2xl font-bold text-emsi sm:text-3xl">Comptes</h1>
      <div className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,16rem),1fr))] gap-[clamp(0.625rem,2dvh,1rem)]">
        <InvitationForm />
        <PromotionForm />
      </div>
    </div>
  );
}
