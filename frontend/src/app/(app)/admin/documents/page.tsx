import { redirect } from "next/navigation";

import { getSession } from "@/lib/session";

export default async function AdminDocumentsPage() {
  const session = await getSession();
  if (session?.role !== "admin") {
    redirect("/chat");
  }

  return (
    <div className="mx-auto max-w-4xl p-8">
      <h1 className="text-3xl font-bold text-emsi">Gestion des documents</h1>
      <p className="mt-2 text-muted">Page réservée aux administrateurs.</p>
    </div>
  );
}
