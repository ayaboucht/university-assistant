import { redirect } from "next/navigation";

import { DocumentsPanel } from "@/components/documents-panel";
import { mockBackendEnabled } from "@/lib/backend-config";
import { getSession } from "@/lib/session";

export default async function AdminDocumentsPage() {
  const session = await getSession();
  if (session?.role !== "admin") {
    redirect("/chat");
  }

  return (
    <div className="mx-auto max-w-4xl space-y-6 p-6 sm:p-8">
      <h1 className="text-3xl font-bold text-emsi">Gestion des documents</h1>
      {mockBackendEnabled() ? (
        <p className="text-sm text-muted">Les documents sont gérés en mode connecté.</p>
      ) : (
        <DocumentsPanel />
      )}
    </div>
  );
}
