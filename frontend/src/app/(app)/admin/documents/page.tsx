import { redirect } from "next/navigation";

import { DocumentsPanel } from "@/components/documents-panel";
import { getSession } from "@/lib/session";

export default async function AdminDocumentsPage() {
  const session = await getSession();
  if (session?.role !== "admin") {
    redirect("/chat");
  }

  return (
    <div className="mx-auto w-full max-w-6xl space-y-5 p-4 sm:p-6">
      <h1 className="text-3xl font-bold text-emsi">Gestion des documents</h1>
      <DocumentsPanel />
    </div>
  );
}
