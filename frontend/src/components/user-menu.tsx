"use client";

import { ChevronDown, LogOut, Settings, ShieldCheck, User } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { UserAvatar } from "@/components/user-avatar";
import { logout } from "@/lib/auth-actions";
import { displayName, displayRole, ROLE_LABELS, type Session } from "@/lib/auth-shared";

const ITEM_STYLE =
  "flex w-full items-center gap-3 rounded-xl px-3 py-2 text-sm font-medium transition hover:bg-emsi-light hover:text-emsi";

export function UserMenu({ session }: { session: Session }) {
  const [isOpen, setIsOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);
  const name = session.name ?? displayName(session.email);

  useEffect(() => {
    if (!isOpen) {
      return;
    }
    function handlePointerDown(event: PointerEvent) {
      if (!containerRef.current?.contains(event.target as Node)) {
        setIsOpen(false);
      }
    }
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setIsOpen(false);
      }
    }
    document.addEventListener("pointerdown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("pointerdown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [isOpen]);

  return (
    <div ref={containerRef} className="relative">
      <button
        type="button"
        onClick={() => setIsOpen((current) => !current)}
        aria-haspopup="menu"
        aria-expanded={isOpen}
        aria-label="Menu du compte"
        className="flex items-center gap-2 rounded-full p-1 pr-2 transition hover:bg-emsi-light"
      >
        <UserAvatar email={session.email} />
        <ChevronDown
          size={16}
          className={`text-muted transition-transform ${isOpen ? "rotate-180" : ""}`}
        />
      </button>

      {isOpen && (
        <div
          role="menu"
          data-surface="panel"
          className="absolute right-0 mt-2 w-72 rounded-2xl border border-emerald-100 bg-white p-2"
        >
          <div className="flex items-center gap-3 border-b border-gray-100 px-3 pt-2 pb-3">
            <UserAvatar email={session.email} size="md" />
            <div className="min-w-0">
              <p className="truncate font-semibold">{name}</p>
              <p className="truncate text-xs text-muted">{session.email}</p>
              <span className="mt-1 inline-flex items-center gap-1 rounded-full bg-emsi-light px-2 py-0.5 text-xs font-semibold text-emsi">
                {session.role === "admin" && <ShieldCheck size={12} />}
                {ROLE_LABELS[displayRole(session.role, session.isSuperAdmin)]}
              </span>
            </div>
          </div>

          <div className="py-2">
            <Link
              href="/profil"
              role="menuitem"
              onClick={() => setIsOpen(false)}
              className={ITEM_STYLE}
            >
              <User size={16} />
              Mon profil
            </Link>
            <Link
              href="/parametres"
              role="menuitem"
              onClick={() => setIsOpen(false)}
              className={ITEM_STYLE}
            >
              <Settings size={16} />
              Paramètres
            </Link>
          </div>

          <form action={logout} className="border-t border-gray-100 pt-2">
            <button
              type="submit"
              role="menuitem"
              className={`${ITEM_STYLE} text-red-600 hover:bg-red-50 hover:text-red-700`}
            >
              <LogOut size={16} />
              Se déconnecter
            </button>
          </form>
        </div>
      )}
    </div>
  );
}
