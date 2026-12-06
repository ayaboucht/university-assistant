import Image from "next/image";

import { ConversationList } from "@/components/chat/conversation-list";
import { NavLink } from "@/components/nav-link";
import { logout } from "@/lib/auth-actions";
import {
  displayName,
  initials,
  ROLE_LABELS,
  type Session,
} from "@/lib/auth-shared";

interface SidebarProps {
  session: Session;
}

export function Sidebar({ session }: SidebarProps) {
  const name = session.name ?? displayName(session.email);

  return (
    <aside className="flex h-full w-full flex-col bg-linear-to-b from-emsi to-emsi-dark p-4 text-white">
      <Image
        src="/images/emsi_logo.png"
        alt="École Marocaine des Sciences de l’Ingénieur"
        width={170}
        height={50}
        className="mb-6 h-12 w-auto self-start"
        priority
      />

      <nav className="flex flex-col gap-1">
        <NavLink href="/chat" label="Assistant" />
        {session.role === "admin" && (
          <>
            <NavLink href="/admin/documents" label="Documents" />
            <NavLink href="/admin/comptes" label="Comptes" />
          </>
        )}
      </nav>

      <ConversationList />

      <div className="mt-4">
        <div className="mb-3 flex items-center gap-3 rounded-2xl border border-white/20 bg-white/10 p-3">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-white font-bold text-emsi">
            {initials(name)}
          </div>
          <div className="min-w-0">
            <p className="truncate font-semibold">{name}</p>
            <p className="truncate text-xs text-white/75">{session.email}</p>
            <span className="mt-1 inline-block rounded-full bg-white/20 px-2 py-0.5 text-xs font-semibold">
              {ROLE_LABELS[session.role]}
            </span>
          </div>
        </div>

        <form action={logout}>
          <button
            type="submit"
            className="w-full rounded-xl border border-white/45 px-4 py-2 text-sm font-semibold transition hover:bg-white hover:text-emsi"
          >
            Se déconnecter
          </button>
        </form>
      </div>
    </aside>
  );
}
