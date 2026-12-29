"use client";

import { Bell, X } from "lucide-react";
import { usePathname, useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

interface AccessRequestItem {
  email: string;
  requested_at: string;
}

const POLL_INTERVAL_MS = 30_000;

export function AccessRequestBell() {
  const router = useRouter();
  const pathname = usePathname();
  const containerRef = useRef<HTMLDivElement>(null);
  const [open, setOpen] = useState(false);
  const [items, setItems] = useState<AccessRequestItem[]>([]);
  const [loaded, setLoaded] = useState(false);

  const loadRequests = useCallback(async () => {
    try {
      const response = await fetch("/api/admin/users/access-requests", {
        cache: "no-store",
      });
      if (!response.ok) return;
      const data = (await response.json()) as AccessRequestItem[];
      setItems(data);
      setLoaded(true);
    } catch {
      // Ignore transient network errors during background polling.
    }
  }, []);

  useEffect(() => {
    const initialTimer = setTimeout(() => {
      void loadRequests();
    }, 0);
    const interval = setInterval(() => {
      void loadRequests();
    }, POLL_INTERVAL_MS);
    return () => {
      clearTimeout(initialTimer);
      clearInterval(interval);
    };
  }, [loadRequests, pathname]);

  useEffect(() => {
    if (!open) return;
    function handleOutsideClick(event: MouseEvent) {
      if (containerRef.current && !containerRef.current.contains(event.target as Node)) {
        setOpen(false);
      }
    }
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") setOpen(false);
    }
    document.addEventListener("mousedown", handleOutsideClick);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handleOutsideClick);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [open]);

  async function handleDismiss(email: string, event: React.MouseEvent) {
    event.stopPropagation();
    setItems((prev) => prev.filter((item) => item.email !== email));
    try {
      await fetch(
        `/api/admin/users/access-requests?email=${encodeURIComponent(email)}`,
        { method: "DELETE" },
      );
    } catch {
      void loadRequests();
    }
  }

  function handleSelect(email: string) {
    setOpen(false);
    router.push(`/admin/comptes?email=${encodeURIComponent(email)}`);
  }

  return (
    <div ref={containerRef} className="relative">
      <button
        type="button"
        onClick={() => {
          const next = !open;
          setOpen(next);
          if (next) void loadRequests();
        }}
        aria-label="Notifications de demandes d’accès"
        aria-expanded={open}
        className="relative rounded-lg p-2 text-emsi-dark transition hover:bg-emerald-100"
      >
        <Bell size={19} aria-hidden="true" />
        {items.length > 0 && (
          <span className="absolute -right-0.5 -top-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-red-600 px-1 text-[10px] font-bold text-white">
            {items.length}
          </span>
        )}
      </button>

      {open && (
        <div
          role="dialog"
          aria-label="Demandes d’accès en attente"
          className="absolute right-0 top-full z-30 mt-2 w-80 overflow-hidden rounded-xl border border-emerald-100 bg-white shadow-lg sm:w-96"
        >
          <div className="flex items-center justify-between border-b border-emerald-100 bg-emerald-50/60 px-4 py-2.5">
            <span className="text-xs font-bold uppercase tracking-wider text-emsi-dark">
              Demandes d’accès
            </span>
            {items.length > 0 && (
              <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-xs font-semibold text-emsi-dark">
                {items.length} en attente
              </span>
            )}
          </div>

          <div className="max-h-72 overflow-y-auto divide-y divide-emerald-50">
            {!loaded ? (
              <p className="px-4 py-4 text-sm text-emsi-muted">Chargement...</p>
            ) : items.length === 0 ? (
              <p className="px-4 py-4 text-sm text-emsi-muted">
                Aucune demande d’accès en attente.
              </p>
            ) : (
              items.map((item) => (
                <div
                  key={item.email}
                  className="flex items-start justify-between gap-2 px-4 py-3 transition hover:bg-emerald-50/60"
                >
                  <button
                    type="button"
                    onClick={() => handleSelect(item.email)}
                    className="min-w-0 flex-1 text-left text-sm text-emsi-dark"
                  >
                    <span className="font-semibold text-emsi">{item.email}</span>{" "}
                    demande l&apos;accès à l&apos;application.
                  </button>
                  <button
                    type="button"
                    onClick={(event) => handleDismiss(item.email, event)}
                    aria-label={`Ignorer la demande de ${item.email}`}
                    className="shrink-0 rounded p-1 text-emsi-muted transition hover:bg-emerald-100 hover:text-emsi-dark"
                  >
                    <X size={14} aria-hidden="true" />
                  </button>
                </div>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  );
}
