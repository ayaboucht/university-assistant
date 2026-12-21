"use client";

import {
  ChevronLeft, ChevronRight, FileText, Loader2, Power, RefreshCw, RotateCcw, Search, Trash2,
} from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";

import { errorMessage, requestApi } from "@/lib/api-response";
import type { components } from "@/lib/api-schema";

type Document = components["schemas"]["DocumentResponse"];
type DocumentStatus = components["schemas"]["DocumentStatus"];
type DocumentPage = components["schemas"]["DocumentPage"];

const DOCUMENTS_PATH = "/api/documents";
const PAGE_SIZES = [5, 10, 20];
const STATUS_LABELS: Record<DocumentStatus, string> = {
  uploaded: "Importé",
  processing: "En cours",
  indexed: "Indexé",
  failed: "Échec",
};
const STATUS_STYLES: Record<DocumentStatus, string> = {
  uploaded: "bg-sky-100 text-sky-800",
  processing: "bg-amber-100 text-amber-800",
  indexed: "bg-emerald-100 text-emerald-800",
  failed: "bg-red-100 text-red-800",
};
const METADATA = [
  { name: "category", label: "Catégorie", type: "text" },
  { name: "academic_year", label: "Année universitaire", type: "text" },
  { name: "program", label: "Filière", type: "text" },
  { name: "semester", label: "Semestre", type: "text" },
  { name: "valid_until", label: "Valide jusqu’au", type: "date" },
  { name: "version", label: "Version", type: "text" },
] as const;
const DATE_FORMAT = new Intl.DateTimeFormat("fr-FR", {
  dateStyle: "medium",
  timeZone: "Africa/Casablanca",
});
const FILTER_STYLE = "h-9 min-w-0 w-full rounded-lg border border-gray-200 bg-white px-2.5 text-sm outline-emsi";
const PAGE_BUTTON = "inline-flex items-center justify-center rounded-lg border border-emerald-100 bg-white p-2 text-emsi-dark hover:bg-emsi-light disabled:opacity-35";

interface DocumentFilters {
  page: number;
  pageSize: number;
  search: string;
  category: string;
  status: DocumentStatus | "";
  active: "" | "true" | "false";
  fileType: "" | "pdf" | "txt";
}

const DEFAULT_FILTERS: DocumentFilters = {
  page: 1,
  pageSize: PAGE_SIZES[0],
  search: "",
  category: "",
  status: "",
  active: "",
  fileType: "",
};

function documentPageUrl(filters: DocumentFilters): string {
  const params = new URLSearchParams({
    page: String(filters.page),
    page_size: String(filters.pageSize),
  });
  if (filters.search.trim()) params.set("search", filters.search.trim());
  if (filters.category) params.set("category", filters.category);
  if (filters.status) params.set("status", filters.status);
  if (filters.active) params.set("is_active", filters.active);
  if (filters.fileType) params.set("file_type", filters.fileType);
  return DOCUMENTS_PATH + "/page?" + params.toString();
}

function DeleteDocumentDialog({
  document,
  busy,
  error,
  onConfirm,
  onDismiss,
}: {
  document: Document;
  busy: boolean;
  error: string | null;
  onConfirm: () => Promise<void>;
  onDismiss: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    dialog.current?.showModal();
  }, []);

  return (
    <dialog
      ref={dialog}
      data-surface="panel"
      aria-labelledby="delete-document-title"
      onCancel={(event) => {
        event.preventDefault();
        if (!busy) onDismiss();
      }}
      className="m-auto w-[calc(100%-2rem)] max-w-md rounded-2xl border border-emerald-100 bg-white p-5 text-foreground backdrop:bg-slate-950/45"
    >
      <div className="space-y-4">
        <div className="flex items-center gap-3">
          <span className="rounded-xl bg-red-50 p-2 text-red-700">
            <Trash2 size={18} aria-hidden="true" />
          </span>
          <h2 id="delete-document-title" className="text-lg font-bold">Supprimer le document</h2>
        </div>
        <p className="text-sm text-muted">
          Le fichier <strong className="break-all">{document.filename}</strong> et tous ses chunks seront définitivement supprimés.
        </p>
        {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
        <div className="flex flex-wrap justify-end gap-2">
          <button type="button" disabled={busy} onClick={onDismiss} className="rounded-xl px-3 py-2 text-sm font-semibold hover:bg-gray-100">
            Annuler
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => void onConfirm()}
            className="rounded-xl bg-red-700 px-4 py-2 text-sm font-semibold text-white hover:bg-red-800 disabled:opacity-50"
          >
            {busy ? "Suppression…" : "Supprimer"}
          </button>
        </div>
      </div>
    </dialog>
  );
}

export function DocumentsPanel() {
  const [filters, setFilters] = useState<DocumentFilters>(DEFAULT_FILTERS);
  const [revision, setRevision] = useState(0);
  const [listing, setListing] = useState<{
    key: string;
    data: DocumentPage | null;
    error: string | null;
  }>({ key: "", data: null, error: null });
  const [busy, setBusy] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<Document | null>(null);

  const url = documentPageUrl(filters);
  const requestKey = url + "|" + revision;
  const loading = listing.key !== requestKey;
  const data = listing.data;
  const total = data?.total ?? 0;
  const page = data?.page ?? 1;
  const pageSize = data?.page_size ?? filters.pageSize;
  const lastPage = Math.max(1, Math.ceil(total / pageSize));
  const categories = data?.categories ?? [];
  const categoryOptions = filters.category && !categories.includes(filters.category)
    ? [...categories, filters.category]
    : categories;
  const filtersActive = Boolean(
    filters.search || filters.category || filters.status || filters.active || filters.fileType
  );

  useEffect(() => {
    const controller = new AbortController();
    void requestApi<DocumentPage>(url, { signal: controller.signal }).then(
      (result) => {
        if (!controller.signal.aborted) {
          setListing({ key: requestKey, data: result, error: null });
        }
      },
      (failure: unknown) => {
        if (!controller.signal.aborted) {
          setListing((current) => ({ ...current, key: requestKey, error: errorMessage(failure) }));
        }
      },
    );
    return () => controller.abort();
  }, [url, requestKey]);

  function changeFilters(changes: Partial<DocumentFilters>) {
    setFilters((current) => ({ ...current, ...changes, page: 1 }));
    setNotice(null);
    setError(null);
  }

  function refresh() {
    setError(null);
    setNotice(null);
    setRevision((current) => current + 1);
  }

  async function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const payload = new FormData(form);
    for (const { name } of METADATA) {
      if (payload.get(name) === "") payload.delete(name);
    }
    setBusy(true);
    setUploading(true);
    setError(null);
    setNotice(null);
    try {
      const document = await requestApi<Document>(DOCUMENTS_PATH, { method: "POST", body: payload });
      setNotice(document.filename + " a été importé.");
      form.reset();
      setFilters((current) => ({ ...current, page: 1 }));
      setRevision((current) => current + 1);
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setUploading(false);
      setBusy(false);
    }
  }

  async function deactivate(document: Document) {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await requestApi<Document>(DOCUMENTS_PATH + "/" + encodeURIComponent(document.id), {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ is_active: false }),
      });
      setNotice(document.filename + " a été désactivé.");
      setRevision((current) => current + 1);
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setBusy(false);
    }
  }

  async function removeDocument(document: Document) {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await requestApi<void>(DOCUMENTS_PATH + "/" + encodeURIComponent(document.id), { method: "DELETE" });
      setDeleteTarget(null);
      setNotice(document.filename + " et ses chunks ont été supprimés.");
      setRevision((current) => current + 1);
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-5">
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

      {error && !deleteTarget && <p role="alert" className="rounded-xl bg-red-50 p-3 text-sm text-red-800">{error}</p>}
      {notice && <p role="status" className="rounded-xl bg-emsi-light p-3 text-sm text-emsi-dark">{notice}</p>}

      <section data-surface="panel" aria-labelledby="documents-title" aria-busy={loading} className="overflow-hidden rounded-2xl border border-emerald-100 bg-white">
        <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-3">
          <div>
            <h2 id="documents-title" className="font-semibold sm:text-lg">Documents importés</h2>
            {!loading && !listing.error && (
              <p role="status" className="text-sm text-muted">{total === 1 ? "1 document" : total + " documents"}</p>
            )}
          </div>
          <div className="flex flex-wrap items-center gap-1">
            {filtersActive && (
              <button
                type="button"
                disabled={busy}
                onClick={() => changeFilters(DEFAULT_FILTERS)}
                className="inline-flex items-center gap-1.5 rounded-lg px-2 py-1.5 text-sm font-semibold text-muted hover:bg-emsi-light disabled:opacity-50"
              >
                <RotateCcw size={14} aria-hidden="true" /> Réinitialiser
              </button>
            )}
            <button type="button" onClick={refresh} disabled={loading || busy} className="inline-flex items-center gap-1.5 rounded-lg px-2 py-1.5 text-sm font-semibold text-emsi-dark hover:bg-emsi-light disabled:opacity-50">
              <RefreshCw size={15} aria-hidden="true" /> Actualiser
            </button>
          </div>
        </div>

        <div className="grid grid-cols-2 gap-2 border-t border-emerald-100/80 bg-emsi-light/25 px-4 py-3 sm:grid-cols-3 xl:grid-cols-5">
          <label className="col-span-2 min-w-0 text-xs font-semibold sm:col-span-2 xl:col-span-1">
            Rechercher
            <div className="relative mt-1">
              <Search size={14} aria-hidden="true" className="pointer-events-none absolute top-1/2 left-2.5 -translate-y-1/2 text-muted" />
              <input type="search" value={filters.search} onChange={(event) => changeFilters({ search: event.target.value })} placeholder="Nom, filière…" maxLength={256} disabled={busy} data-surface="inset" className={FILTER_STYLE + " pl-8"} />
            </div>
          </label>
          <label className="min-w-0 text-xs font-semibold">
            Catégorie
            <select value={filters.category} onChange={(event) => changeFilters({ category: event.target.value })} disabled={busy} className={FILTER_STYLE + " mt-1"}>
              <option value="">Toutes catégories</option>
              {categoryOptions.map((category) => <option key={category} value={category}>{category}</option>)}
            </select>
          </label>
          <label className="min-w-0 text-xs font-semibold">
            Format
            <select value={filters.fileType} onChange={(event) => changeFilters({ fileType: event.target.value as DocumentFilters["fileType"] })} disabled={busy} className={FILTER_STYLE + " mt-1"}>
              <option value="">Tous les formats</option>
              <option value="pdf">PDF</option>
              <option value="txt">TXT</option>
            </select>
          </label>
          <label className="min-w-0 text-xs font-semibold">
            Indexation
            <select value={filters.status} onChange={(event) => changeFilters({ status: event.target.value as DocumentFilters["status"] })} disabled={busy} className={FILTER_STYLE + " mt-1"}>
              <option value="">Tous les statuts</option>
              {Object.entries(STATUS_LABELS).map(([status, label]) => <option key={status} value={status}>{label}</option>)}
            </select>
          </label>
          <label className="min-w-0 text-xs font-semibold">
            État
            <select value={filters.active} onChange={(event) => changeFilters({ active: event.target.value as DocumentFilters["active"] })} disabled={busy} className={FILTER_STYLE + " mt-1"}>
              <option value="">Tous les états</option>
              <option value="true">Actif</option>
              <option value="false">Désactivé</option>
            </select>
          </label>
        </div>

        {loading ? (
          <p role="status" className="border-t border-emerald-100 p-5 text-center text-sm text-muted">Chargement des documents…</p>
        ) : listing.error ? (
          <p role="alert" className="border-t border-emerald-100 p-5 text-sm text-red-700">{listing.error}</p>
        ) : !data?.items.length ? (
          <p className="border-t border-emerald-100 p-5 text-center text-sm text-muted">
            {filtersActive ? "Aucun document ne correspond aux filtres." : "Aucun document importé."}
          </p>
        ) : (
          <div data-scroll-region="documents" className="overflow-x-auto border-t border-emerald-100">
            <table className="w-full min-w-[43rem] text-left text-sm">
              <thead className="bg-emsi-light text-emsi-dark">
                <tr>
                  <th scope="col" className="px-4 py-2">Fichier</th>
                  <th scope="col" className="px-3 py-2">Indexation</th>
                  <th scope="col" className="px-3 py-2">État</th>
                  <th scope="col" className="px-3 py-2">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-emerald-100">
                {data.items.map((document) => (
                  <tr key={document.id} className="hover:bg-emsi-light/30">
                    <th scope="row" className="px-4 py-3 text-left font-medium break-all">
                      <span className="flex items-start gap-2">
                        <FileText size={17} aria-hidden="true" className="mt-0.5 shrink-0 text-emsi" />
                        <span className="min-w-0">
                          {document.filename}
                          <span className="block text-xs font-normal text-muted">
                            {DATE_FORMAT.format(new Date(document.uploaded_at))}
                            {document.category && " · " + document.category}
                          </span>
                        </span>
                      </span>
                    </th>
                    <td className="px-3 py-3">
                      <span className={"inline-flex rounded-full px-2 py-1 text-xs font-semibold " + STATUS_STYLES[document.status]}>
                        {STATUS_LABELS[document.status]}
                      </span>
                      {document.error_message && <p className="mt-1 max-w-56 break-words text-xs text-red-700">{document.error_message}</p>}
                    </td>
                    <td className="px-3 py-3 whitespace-nowrap">
                      <span className={"inline-flex rounded-full px-2 py-1 text-xs font-semibold " + (document.is_active ? "bg-emerald-100 text-emerald-800" : "bg-slate-100 text-slate-700")}>
                        {document.is_active ? "Actif" : "Désactivé"}
                      </span>
                    </td>
                    <td className="px-3 py-3">
                      <div className="flex flex-wrap items-center gap-2">
                        {document.is_active && (
                          <button type="button" onClick={() => void deactivate(document)} disabled={busy} aria-label={"Désactiver " + document.filename} className="inline-flex items-center gap-1 rounded-lg border border-emerald-100 px-2 py-1 text-xs font-semibold text-emsi-dark hover:bg-emsi-light disabled:opacity-50">
                            <Power size={14} aria-hidden="true" /> Désactiver
                          </button>
                        )}
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => { setError(null); setDeleteTarget(document); }}
                          aria-label={"Supprimer " + document.filename}
                          className="inline-flex items-center gap-1 rounded-lg border border-red-200 px-2 py-1 text-xs font-semibold text-red-700 hover:bg-red-50 disabled:opacity-50"
                        >
                          <Trash2 size={14} aria-hidden="true" /> Supprimer
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {!loading && !listing.error && (
          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-emerald-100 px-4 py-3 text-sm">
            <label className="flex items-center gap-2 text-xs font-medium text-muted">
              Par page
              <select value={filters.pageSize} onChange={(event) => changeFilters({ pageSize: Number(event.target.value) })} disabled={busy} className="rounded-lg border border-gray-200 bg-white px-2 py-1 text-sm text-foreground outline-emsi">
                {PAGE_SIZES.map((size) => <option key={size} value={size}>{size}</option>)}
              </select>
            </label>
            <p className="text-xs text-muted">
              {total === 0 ? "0 document" : ((page - 1) * pageSize + 1) + "–" + ((page - 1) * pageSize + (data?.items.length ?? 0)) + " sur " + total}
            </p>
            <div className="flex items-center gap-2">
              <button type="button" aria-label="Page précédente" disabled={busy || page <= 1} onClick={() => setFilters((current) => ({ ...current, page: page - 1 }))} className={PAGE_BUTTON}>
                <ChevronLeft size={16} aria-hidden="true" />
              </button>
              <span className="whitespace-nowrap text-xs font-semibold text-emsi-dark">Page {page} / {lastPage}</span>
              <button type="button" aria-label="Page suivante" disabled={busy || page >= lastPage} onClick={() => setFilters((current) => ({ ...current, page: page + 1 }))} className={PAGE_BUTTON}>
                <ChevronRight size={16} aria-hidden="true" />
              </button>
            </div>
          </div>
        )}
      </section>

      {deleteTarget && (
        <DeleteDocumentDialog
          key={deleteTarget.id}
          document={deleteTarget}
          busy={busy}
          error={error}
          onConfirm={() => removeDocument(deleteTarget)}
          onDismiss={() => { setDeleteTarget(null); setError(null); }}
        />
      )}
    </div>
  );
}
