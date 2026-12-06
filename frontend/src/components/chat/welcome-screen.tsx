"use client";

import {
  ArrowRight,
  BookOpen,
  ClipboardCheck,
  GraduationCap,
  Wallet,
  type LucideIcon,
} from "lucide-react";

interface Suggestion {
  icon: LucideIcon;
  title: string;
  question: string;
}

const SUGGESTIONS: Suggestion[] = [
  {
    icon: ClipboardCheck,
    title: "Examens",
    question: "Quel retard est toléré pour entrer en salle d’examen\u00a0?",
  },
  {
    icon: Wallet,
    title: "Scolarité",
    question: "Quelles sont les dates limites de paiement des frais de scolarité\u00a0?",
  },
  {
    icon: BookOpen,
    title: "Modules",
    question:
      "Quel est le coefficient du module Programmation Avancée au semestre 1 de la 4IIR\u00a0?",
  },
  {
    icon: GraduationCap,
    title: "Masters",
    question: "Quels sont les débouchés du Master MIAGE IA2\u00a0?",
  },
];

export function WelcomeScreen({
  firstName,
  isBusy,
  sendMessage,
}: {
  firstName: string;
  isBusy: boolean;
  sendMessage: (text: string) => Promise<boolean>;
}) {
  const greeting = firstName ? `Bonjour ${firstName}` : "Bonjour";

  return (
    <div className="chat-welcome mx-auto w-full max-w-3xl px-4 sm:px-6">
      <header className="chat-welcome-heading text-center">
        <h1 className="text-2xl font-bold tracking-tight text-balance text-emsi sm:text-3xl">
          {greeting}, comment puis-je t’aider&nbsp;?
        </h1>
        <p className="chat-welcome-subtitle mx-auto mt-3 flex max-w-xl items-center justify-center gap-3 text-sm leading-relaxed text-foreground sm:gap-4 sm:text-base">
          <span aria-hidden="true" className="h-px w-4 shrink-0 bg-linear-to-r from-transparent to-emsi/55 sm:w-9" />
          <span className="text-balance">
            <strong className="font-semibold text-emsi-dark">Pose une question</strong>
            {" "}ou <strong className="font-semibold text-emsi-dark">choisis un sujet</strong> pour commencer.
          </span>
          <span aria-hidden="true" className="h-px w-4 shrink-0 bg-linear-to-l from-transparent to-emsi/55 sm:w-9" />
        </p>
      </header>

      <div className="chat-welcome-cards">
        {SUGGESTIONS.map(({ icon: Icon, title, question }) => (
          <button
            key={title}
            type="button"
            data-surface="card"
            disabled={isBusy}
            onClick={() => void sendMessage(question)}
            className="chat-welcome-card flex min-h-0 min-w-0 flex-col items-start rounded-2xl border border-emerald-100 bg-white text-left disabled:opacity-60"
          >
            <div className="chat-welcome-card-heading mb-3 flex shrink-0 items-center gap-3">
              <span data-surface="tile" className="chat-welcome-card-icon flex size-9 shrink-0 items-center justify-center rounded-xl bg-emsi-light text-emsi-dark">
                <Icon size={20} aria-hidden="true" />
              </span>
              <span className="font-bold">{title}</span>
            </div>
            <p className="chat-welcome-card-question mb-3 text-sm text-muted">{question}</p>
            <span className="chat-welcome-card-action mt-auto inline-flex items-center gap-1 text-sm font-semibold text-emsi">
              Poser cette question
              <ArrowRight size={14} className="shrink-0" aria-hidden="true" />
            </span>
          </button>
        ))}
      </div>
    </div>
  );
}
