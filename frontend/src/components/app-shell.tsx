"use client";

import { useState, useSyncExternalStore, type CSSProperties, type ReactNode } from "react";

import { Topbar } from "@/components/topbar";
import type { Session } from "@/lib/auth-shared";

const DESKTOP_QUERY = "(min-width: 1024px)";

const CAMPUS_BACKDROP: CSSProperties = {
  position: "absolute",
  inset: "0 0 auto",
  height: "min(calc(100dvh - 3.5rem), clamp(19rem, 48vw, 35rem))",
  background: `
    linear-gradient(
      to bottom,
      rgb(247 250 248 / 87%),
      rgb(247 250 248 / 67%) 38%,
      rgb(247 250 248 / 81%) 69%,
      var(--background, #f7faf8)
    ),
    url("/images/chat-campus.webp") center 38% / cover no-repeat
  `,
};

function subscribeToViewport(callback: () => void): () => void {
  const query = window.matchMedia(DESKTOP_QUERY);
  query.addEventListener("change", callback);
  return () => query.removeEventListener("change", callback);
}

function getIsDesktop(): boolean {
  return window.matchMedia(DESKTOP_QUERY).matches;
}

interface AppShellProps {
  session: Session;
  sidebar: ReactNode;
  children: ReactNode;
}

export function AppShell({ session, sidebar, children }: AppShellProps) {
  const isDesktop = useSyncExternalStore(
    subscribeToViewport,
    getIsDesktop,
    () => true,
  );
  const [userChoice, setUserChoice] = useState<boolean | null>(null);
  const isOpen = userChoice ?? isDesktop;

  return (
    <div className="flex min-h-dvh">
      {isOpen && (
        <button
          type="button"
          aria-label="Fermer le menu"
          onClick={() => setUserChoice(false)}
          className="fixed inset-0 z-30 bg-black/40 lg:hidden"
        />
      )}

      <div
        className={`fixed inset-y-0 left-0 z-40 w-72 transition-[transform,margin] duration-300 ease-out lg:sticky lg:top-0 lg:z-auto lg:h-dvh lg:shrink-0 ${
          isOpen ? "translate-x-0" : "-translate-x-full lg:-ml-72"
        }`}
      >
        {sidebar}
      </div>

      <div className="flex min-w-0 flex-1 flex-col">
        <Topbar
          session={session}
          isSidebarOpen={isOpen}
          onToggleSidebar={() => setUserChoice(!isOpen)}
        />
        <main className="flex-1" style={{ isolation: "isolate" }}>
          <div
            aria-hidden="true"
            style={{ position: "sticky", top: "3.5rem", zIndex: -1, height: 0, pointerEvents: "none" }}
          >
            <div style={CAMPUS_BACKDROP} />
          </div>
          {children}
        </main>
      </div>
    </div>
  );
}
