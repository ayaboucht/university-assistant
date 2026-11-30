import { BadgeCheck, Check, Mail, ShieldCheck } from "lucide-react";
import { redirect } from "next/navigation";

import { UserAvatar } from "@/components/user-avatar";
import {
  displayName,
  ROLE_LABELS,
  ROLE_PERMISSIONS,
} from "@/lib/auth-shared";
import { getSession } from "@/lib/session";

export default async function ProfilePage() {
  const session = await getSession();
  if (!session) {
    redirect("/login");
  }

  const name = displayName(session.email);
  const isDevLogin = process.env.DEV_LOGIN === "true";
  const connection = isDevLogin
    ? "Connexion de test (développement)"
    : "Compte Microsoft EMSI";

  return (
    <div className="mx-auto max-w-3xl space-y-6 p-8">
      <section className="overflow-hidden rounded-3xl border border-emerald-100 bg-white shadow-sm">
        <div className="h-24 bg-linear-to-r from-emsi to-emsi-dark" />
        <div className="px-8 pb-8">
          <div className="-mt-10 flex items-end gap-4">
            <div className="rounded-full border-4 border-white">
              <UserAvatar email={session.email} size="lg" />
            </div>
            <div className="pb-1">
              <h1 className="text-2xl font-bold">{name}</h1>
              <span className="mt-1 inline-flex items-center gap-1 rounded-full bg-emsi-light px-3 py-0.5 text-sm font-semibold text-emsi">
                {session.role === "admin" && <ShieldCheck size={14} />}
                {ROLE_LABELS[session.role]}
              </span>
            </div>
          </div>

          <dl className="mt-8 grid gap-4 sm:grid-cols-2">
            <div className="rounded-2xl bg-gray-50 p-4">
              <dt className="flex items-center gap-2 text-sm text-muted">
                <Mail size={16} />
                Adresse académique
              </dt>
              <dd className="mt-1 font-semibold break-all">{session.email}</dd>
            </div>
            <div className="rounded-2xl bg-gray-50 p-4">
              <dt className="flex items-center gap-2 text-sm text-muted">
                <BadgeCheck size={16} />
                Mode de connexion
              </dt>
              <dd className="mt-1 font-semibold">{connection}</dd>
            </div>
          </dl>

          <p className="mt-4 text-sm text-muted">
            Ces informations viennent de ton compte EMSI et ne sont pas
            modifiables ici.
          </p>
        </div>
      </section>

      <section className="rounded-3xl border border-emerald-100 bg-white p-8 shadow-sm">
        <h2 className="text-lg font-bold">Ce que tu peux faire</h2>
        <ul className="mt-4 space-y-3">
          {ROLE_PERMISSIONS[session.role].map((permission) => (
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
