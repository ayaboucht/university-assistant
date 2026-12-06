"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";

interface NavLinkProps {
  href: string;
  label: string;
  icon: ReactNode;
}

export function NavLink({ href, label, icon }: NavLinkProps) {
  const pathname = usePathname();
  const isActive = pathname === href || pathname.startsWith(`${href}/`);
  const style = isActive
    ? "border-white/20 bg-white/15 text-white"
    : "border-transparent text-white/85 hover:bg-white/10 hover:text-white";

  return (
    <Link
      href={href}
      aria-current={isActive ? "page" : undefined}
      className={`flex items-center gap-3 rounded-xl border px-3 py-2.5 text-sm font-semibold transition ${style}`}
    >
      <span aria-hidden="true" className="text-emerald-100">{icon}</span>
      {label}
    </Link>
  );
}
