"use client";

import { Files, KeyRound, MessageSquare, PanelLeft, Settings, User, UsersRound } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { usePathname } from "next/navigation";

import { AccessRequestBell } from "@/components/access-request-bell";
import { UserMenu } from "@/components/user-menu";
import type { Session } from "@/lib/auth-shared";

const PAGES: Record<string, { title: string; icon: LucideIcon }> = {
  "/chat": { title: "Assistant", icon: MessageSquare },
  "/admin/documents": { title: "Gestion des documents", icon: Files },
  "/admin/comptes": { title: "Comptes", icon: UsersRound },
  "/profil": { title: "Mon profil", icon: User },
  "/profil/mot-de-passe": { title: "Mot de passe", icon: KeyRound },
  "/parametres": { title: "Paramètres", icon: Settings },
};

interface TopbarProps {
  session: Session;
  isSidebarOpen: boolean;
  onToggleSidebar: () => void;
}

export function Topbar({ session, isSidebarOpen, onToggleSidebar }: TopbarProps) {
  const pathname = usePathname();
  const { title = "", icon: PageIcon } = PAGES[pathname] ?? {};

  return (
    <header data-surface="toolbar" className="sticky top-0 z-20 flex h-14 shrink-0 items-center justify-between gap-2 border-b border-emerald-100 bg-white px-3 sm:px-4">
      <div className="flex min-w-0 items-center gap-2 sm:gap-3">
        <button
          type="button"
          onClick={onToggleSidebar}
          aria-label={isSidebarOpen ? "Masquer le menu" : "Afficher le menu"}
          aria-expanded={isSidebarOpen}
          className="shrink-0 rounded-lg p-2 text-emsi-dark transition hover:bg-emerald-100"
        >
          <PanelLeft size={19} aria-hidden="true" />
        </button>
        <span className="h-5 w-px shrink-0 bg-emerald-200" aria-hidden="true" />
        {PageIcon && <PageIcon size={16} className="hidden shrink-0 text-emsi sm:block" aria-hidden="true" />}
        <h2 className="shrink-0 text-sm font-bold text-emsi-dark">{title}</h2>
      </div>
      <div className="flex items-center gap-2">
        {session.role === "admin" && <AccessRequestBell />}
        <UserMenu session={session} />
      </div>
    </header>
  );
}
