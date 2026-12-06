import { Files, LogOut, MessageSquare, UsersRound } from "lucide-react";
import Image from "next/image";

import { ConversationList } from "@/components/chat/conversation-list";
import { NavLink } from "@/components/nav-link";
import { logout } from "@/lib/auth-actions";
import type { Session } from "@/lib/auth-shared";

interface SidebarProps {
  session: Session;
}

export function Sidebar({ session }: SidebarProps) {
  return (
    <aside data-surface="sidebar" className="flex h-full w-full flex-col bg-emsi-dark p-4 text-white">
      <Image
        src="/images/emsi_logo.png"
        alt="École Marocaine des Sciences de l’Ingénieur"
        width={170}
        height={50}
        className="mb-6 h-12 w-auto self-start"
        priority
      />

      <nav aria-label="Navigation principale" className="flex flex-col gap-1">
        <NavLink href="/chat" label="Assistant" icon={<MessageSquare size={17} />} />
        {session.role === "admin" && (
          <>
            <NavLink href="/admin/documents" label="Documents" icon={<Files size={17} />} />
            <NavLink href="/admin/comptes" label="Comptes" icon={<UsersRound size={17} />} />
          </>
        )}
      </nav>

      <ConversationList />

      <div className="mt-3 shrink-0 border-t border-white/15 pt-3">
        <form action={logout}>
          <button
            type="submit"
            className="flex w-full items-center justify-center gap-2 rounded-xl border border-white/25 px-4 py-2 text-sm font-semibold transition hover:bg-white/15"
          >
            <LogOut size={16} aria-hidden="true" />
            Se déconnecter
          </button>
        </form>
      </div>
    </aside>
  );
}
