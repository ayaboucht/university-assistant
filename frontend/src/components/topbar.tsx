"use client";

import { Menu } from "lucide-react";
import { usePathname } from "next/navigation";

import { UserMenu } from "@/components/user-menu";
import type { Session } from "@/lib/auth-shared";

const PAGE_TITLES: Record<string, string> = {
  "/chat": "Assistant",
  "/admin/documents": "Gestion des documents",
  "/admin/comptes": "Comptes",
  "/profil": "Mon profil",
  "/parametres": "Paramètres",
};

interface TopbarProps {
  session: Session;
  isSidebarOpen: boolean;
  onToggleSidebar: () => void;
}

export function Topbar({ session, isSidebarOpen, onToggleSidebar }: TopbarProps) {
  const pathname = usePathname();
  const title = PAGE_TITLES[pathname] ?? "";

  return (
    <header className="sticky top-0 z-20 flex h-14 shrink-0 items-center justify-between border-b border-emerald-100 bg-white/80 px-4 backdrop-blur">
      <div className="flex items-center gap-3">
        <button
          type="button"
          onClick={onToggleSidebar}
          aria-label={isSidebarOpen ? "Masquer le menu" : "Afficher le menu"}
          aria-expanded={isSidebarOpen}
          className="rounded-lg p-2 text-muted transition hover:bg-emsi-light hover:text-emsi"
        >
          <Menu size={20} />
        </button>
        <h2 className="font-semibold">{title}</h2>
      </div>
      <UserMenu session={session} />
    </header>
  );
}
