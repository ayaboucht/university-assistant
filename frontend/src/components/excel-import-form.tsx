"use client";

import { FileSpreadsheet, Loader2, Upload } from "lucide-react";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

interface BulkImportError {
  row: number;
  email: string;
  detail: string;
}

interface BulkImportResult {
  created: number;
  skipped: number;
  errors: BulkImportError[];
  created_emails: string[];
}

export function ExcelImportForm() {
  const router = useRouter();
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [pending, setPending] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [result, setResult] = useState<BulkImportResult | null>(null);

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file || pending) return;

    setPending(true);
    setErrorMessage(null);
    setResult(null);

    try {
      const formData = new FormData();
      formData.append("file", file);
      const response = await fetch("/api/admin/users/import", {
        method: "POST",
        body: formData,
      });

      const body = (await response.json()) as BulkImportResult & { detail?: string };
      if (!response.ok) {
        setErrorMessage(body.detail ?? "Impossible d’importer ce fichier.");
        return;
      }

      setResult(body);
      setFile(null);
      if (fileInputRef.current) {
        fileInputRef.current.value = "";
      }
      if (body.created > 0) {
        router.refresh();
      }
    } catch {
      setErrorMessage("Le serveur est temporairement indisponible.");
    } finally {
      setPending(false);
    }
  }

  return (
    <section
      data-surface="card"
      className="rounded-xl border border-emerald-100 bg-white p-6 shadow-sm"
    >
      <div className="flex items-center gap-2">
        <FileSpreadsheet size={20} className="text-emsi" aria-hidden="true" />
        <h2 className="text-base font-bold text-emsi-dark">
          Importer des étudiants (Excel / CSV)
        </h2>
      </div>
      <p className="mt-1 text-sm text-emsi-muted">
        Importe un fichier (.xlsx ou .csv) contenant les noms et adresses académiques des
        étudiants. Les colonnes supplémentaires (filière, année, groupe…) sont ignorées et
        les identifiants sont envoyés automatiquement.
      </p>

      <form onSubmit={handleSubmit} className="mt-4 flex flex-col gap-4 sm:flex-row sm:items-end">
        <div className="min-w-0 flex-1">
          <label htmlFor="students-excel" className="mb-1 block text-sm font-semibold">
            Fichier Excel ou CSV
          </label>
          <input
            ref={fileInputRef}
            id="students-excel"
            type="file"
            accept=".xlsx,.xlsm,.csv"
            disabled={pending}
            onChange={(event) => {
              setFile(event.target.files?.[0] ?? null);
              setErrorMessage(null);
            }}
            className="block w-full rounded-lg border border-emerald-200 bg-white px-3 py-2 text-sm text-emsi-dark file:mr-3 file:rounded-md file:border-0 file:bg-emerald-50 file:px-3 file:py-1.5 file:text-xs file:font-semibold file:text-emsi-dark hover:file:bg-emerald-100"
          />
        </div>
        <button
          type="submit"
          disabled={!file || pending}
          className="inline-flex h-10 shrink-0 items-center justify-center gap-2 rounded-lg bg-emsi px-5 text-sm font-semibold text-white transition hover:bg-emsi-dark disabled:opacity-60"
        >
          {pending ? (
            <>
              <Loader2 size={16} className="animate-spin" aria-hidden="true" />
              Importation et envoi en cours...
            </>
          ) : (
            <>
              <Upload size={16} aria-hidden="true" />
              Importer et inviter
            </>
          )}
        </button>
      </form>

      {errorMessage && (
        <p className="mt-4 rounded-lg border border-red-200 bg-red-50 px-4 py-2 text-sm text-red-900">
          {errorMessage}
        </p>
      )}

      {result && (
        <div className="mt-4 space-y-2 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-950">
          <p className="font-semibold">
            Import terminé : {result.created} compte(s) créé(s) et invité(s),{" "}
            {result.skipped} ignoré(s) (déjà existants).
          </p>
          {result.errors.length > 0 && (
            <div className="mt-2 rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-950">
              <p className="font-semibold">
                {result.errors.length} ligne(s) en erreur :
              </p>
              <ul className="mt-1 list-disc space-y-0.5 pl-4">
                {result.errors.map((err) => (
                  <li key={`${err.row}-${err.email}`}>
                    Ligne {err.row} ({err.email}) : {err.detail}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
