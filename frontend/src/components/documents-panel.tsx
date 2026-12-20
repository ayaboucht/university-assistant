"use client";

import { Loader2 } from "lucide-react";
import { useCallback, useEffect, useState, type FormEvent } from "react";

import { errorMessage, requestApi } from "@/lib/api-response";
import type { components } from "@/lib/api-schema";

type Document = components["schemas"]["DocumentResponse"];
type DocumentStatus = components["schemas"]["DocumentStatus"];

const DOCUMENTS_PATH = "/api/documents";
const STATUS_LABELS: Record<DocumentStatus, string> = {
  uploaded: "Importé",
  processing: "En cours",
  indexed: "Indexé",
  failed: "Échec",
};
const METADATA = [
  { name: "category", label: "Catégorie", type: "text" },
  { name: "academic_year", label: "Année universitaire", type: "text" },
  { name: "program", label: "Filière", type: "text" },
  { name: "semester", label: "Semestre", type: "text" },
  { name: "valid_until", label: "Valide jusqu’au", type: "date" },
  { name: "version", label: "Version", type: "text" },
] as const;
const DATE_FORMAT = new Intl.DateTimeFormat("fr-FR", { dateStyle: "medium" });

export function DocumentsPanel() {
  const [documents, setDocuments] = useState<Document[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadDocuments = useCallback((signal?: AbortSignal) => {
    return requestApi<Document[]>(DOCUMENTS_PATH, { signal })
      .then(
        (list) => {
          if (!signal?.aborted) {
            setDocuments(list);
          }
        },
        (failure: unknown) => {
          if (!signal?.aborted) {
            setError(errorMessage(failure));
          }
        },
      )
      .finally(() => {
        if (!signal?.aborted) {
          setLoading(false);
        }
      });
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void loadDocuments(controller.signal);
    return () => controller.abort();
  }, [loadDocuments]);

  function refresh() {
    setError(null);
    setNotice(null);
    setLoading(true);
    void loadDocuments();
  }

  async function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    for (const { name } of METADATA) {
      if (data.get(name) === "") {
        data.delete(name);
      }
    }
    setBusy(true);
    setUploading(true);
    setError(null);
    setNotice(null);
    try {
      const document = await requestApi<Document>(DOCUMENTS_PATH, { method: "POST", body: data });
      setDocuments((current) => [document, ...current]);
      setNotice(`${document.filename} a été importé.`);
      form.reset();
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setUploading(false);
      setBusy(false);
    }
  }

  async function deactivate(id: string) {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const document = await requestApi<Document>(`${DOCUMENTS_PATH}/${encodeURIComponent(id)}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ is_active: false }),
      });
      setDocuments((current) => current.map((item) => item.id === id ? document : item));
      setNotice(`${document.filename} a été désactivé.`);
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <form onSubmit={upload} data-surface="panel" className="space-y-4 rounded-2xl border border-emerald-100 bg-white p-5">
        <label className="block space-y-2">
          <span className="block font-semibold">Fichier PDF ou TXT</span>
          <input
            name="file"
            type="file"
            accept=".pdf,.txt"
            required
            className="block w-full text-sm file:mr-3 file:rounded-lg file:border-0 file:bg-emsi-light file:px-3 file:py-2 file:font-semibold file:text-emsi"
          />
        </label>
        <details>
          <summary className="cursor-pointer text-sm font-medium text-emsi">Métadonnées facultatives</summary>
          <div className="mt-3 grid gap-3 sm:grid-cols-2">
            {METADATA.map(({ name, label, type }) => (
              <label key={name} className="flex flex-col gap-1 text-sm">
                {label}
                <input name={name} type={type} data-surface="inset" className="rounded-lg border border-gray-300 px-2 py-1.5 outline-emsi" />
              </label>
            ))}
          </div>
        </details>
        <button
          type="submit"
          data-surface="primary"
          disabled={loading || busy}
          className="inline-flex items-center gap-2 rounded-xl bg-emsi px-4 py-2 text-sm font-semibold text-white hover:bg-emsi-dark disabled:opacity-50"
        >
          {uploading && <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />}
          {uploading ? "Importation en cours..." : "Importer"}
        </button>
      </form>
      {error && <p role="alert" className="rounded-xl bg-red-50 p-3 text-sm text-red-800">{error}</p>}
      {notice && <p role="status" className="rounded-xl bg-emsi-light p-3 text-sm text-emsi-dark">{notice}</p>}
      <section data-surface="panel" className="overflow-hidden rounded-2xl border border-emerald-100 bg-white">
        <div className="flex items-center justify-between gap-3 border-b border-emerald-100 px-5 py-3">
          <h2 className="font-semibold">Documents importés</h2>
          <button type="button" onClick={refresh} disabled={loading || busy} className="rounded-lg px-2 py-1 text-sm font-semibold text-emsi hover:bg-emsi-light disabled:opacity-50">
            Actualiser
          </button>
        </div>
        {loading ? (
          <p role="status" className="p-5 text-sm text-muted">Chargement des documents…</p>
        ) : documents.length === 0 ? (
          !error && <p className="p-5 text-sm text-muted">Aucun document importé.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-gray-50 text-muted">
                <tr>
                  <th scope="col" className="px-5 py-2">Fichier</th>
                  <th scope="col" className="px-5 py-2">Indexation</th>
                  <th scope="col" className="px-5 py-2">État</th>
                  <th scope="col" className="px-5 py-2">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {documents.map((document) => (
                  <tr key={document.id}>
                    <th scope="row" className="px-5 py-3 font-medium break-all">
                      {document.filename}
                      <span className="block text-xs font-normal text-muted">
                        {DATE_FORMAT.format(new Date(document.uploaded_at))}
                        {document.category && ` · ${document.category}`}
                      </span>
                    </th>
                    <td className="px-5 py-3">
                      <span className="rounded-full bg-emsi-light px-2 py-1 text-xs font-medium text-emsi-dark">
                        {STATUS_LABELS[document.status]}
                      </span>
                      {document.error_message && <p className="mt-1 text-xs text-red-700">{document.error_message}</p>}
                    </td>
                    <td className="px-5 py-3 text-muted">{document.is_active ? "Actif" : "Désactivé"}</td>
                    <td className="px-5 py-3">
                      {document.is_active && (
                        <button
                          type="button"
                          onClick={() => void deactivate(document.id)}
                          disabled={busy || loading}
                          aria-label={`Désactiver ${document.filename}`}
                          className="rounded-lg border border-red-200 px-2 py-1 font-medium text-red-700 hover:bg-red-50 disabled:opacity-50"
                        >
                          Désactiver
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
