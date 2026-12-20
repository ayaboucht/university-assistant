import { BadgeCheck, Check, KeyRound, Mail, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { redirect } from "next/navigation";

import { UserAvatar } from "@/components/user-avatar";
import {
  displayName,
  displayRole,
  ROLE_LABELS,
  ROLE_PERMISSIONS,
  SUPER_ADMIN_PERMISSIONS,
} from "@/lib/auth-shared";
import { getSession } from "@/lib/session";

export default async function ProfilePage() {
  const session = await getSession();
  if (!session) {
    redirect("/login");
  }

  const name = session.name ?? displayName(session.email);
  const permissions = session.isSuperAdmin ? SUPER_ADMIN_PERMISSIONS : ROLE_PERMISSIONS[session.role];

  return (
    <div className="mx-auto max-w-3xl space-y-6 p-4 sm:p-8">
      <section data-surface="panel" className="overflow-hidden rounded-3xl border border-emerald-100 bg-white">
        <div aria-hidden="true" data-surface="banner" className="h-20 bg-emsi-dark sm:h-24" />
        <div className="px-5 pb-6 sm:px-8 sm:pb-8">
          <div className="flex items-start gap-3 sm:gap-4">
            <div className="-mt-9 shrink-0 rounded-full border-4 border-white bg-white">
              <UserAvatar email={session.email} size="lg" />
            </div>
            <div className="min-w-0 pt-3">
              <h1 className="text-xl leading-tight font-bold wrap-break-word text-foreground sm:text-2xl">{name}</h1>
              <span className="mt-2 inline-flex items-center gap-1 rounded-full bg-emsi-light px-3 py-0.5 text-sm font-semibold text-emsi-dark">
                {session.role === "admin" && <ShieldCheck size={14} aria-hidden="true" />}
                {ROLE_LABELS[displayRole(session.role, session.isSuperAdmin)]}
              </span>
            </div>
          </div>

          <dl className="mt-8 grid gap-4 sm:grid-cols-2">
            <div data-surface="inset" className="rounded-2xl bg-gray-50 p-4">
              <dt className="flex items-center gap-2 text-sm text-muted">
                <Mail size={16} />
                Adresse e-mail
              </dt>
              <dd className="mt-1 font-semibold break-all">{session.email}</dd>
            </div>
            <div data-surface="inset" className="rounded-2xl bg-gray-50 p-4">
              <dt className="flex items-center gap-2 text-sm text-muted">
                <BadgeCheck size={16} />
                Mode de connexion
              </dt>
              <dd className="mt-1 font-semibold">Compte académique EMSI</dd>
            </div>
          </dl>
          <Link
            href="/profil/mot-de-passe"
            className="mt-5 inline-flex items-center gap-2 rounded-xl border border-emsi px-4 py-2 text-sm font-semibold text-emsi-dark hover:bg-emsi-light"
          >
            <KeyRound size={16} aria-hidden="true" />
            Changer le mot de passe
          </Link>
        </div>
      </section>

      <section data-surface="panel" className="rounded-3xl border border-emerald-100 bg-white p-5 sm:p-8">
        <h2 className="text-lg font-bold">Ce que tu peux faire</h2>
        <ul className="mt-4 space-y-3">
          {permissions.map((permission) => (
            <li key={permission} className="flex items-start gap-3">
              <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-emsi-light text-emsi">
                <Check size={12} strokeWidth={3} />
              </span>
              <span>{permission}</span>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
