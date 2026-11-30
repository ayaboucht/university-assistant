"use client";

import {
  ArrowRight,
  BookOpen,
  ClipboardCheck,
  GraduationCap,
  Wallet,
  type LucideIcon,
} from "lucide-react";

import { useChat } from "@/components/chat/chat-provider";

interface Suggestion {
  icon: LucideIcon;
  title: string;
  question: string;
}

const SUGGESTIONS: Suggestion[] = [
  {
    icon: ClipboardCheck,
    title: "Examens",
    question: "Quel retard est toléré pour entrer en salle d’examen ?",
  },
  {
    icon: Wallet,
    title: "Scolarité",
    question: "Quelles sont les dates limites de paiement des frais de scolarité ?",
  },
  {
    icon: BookOpen,
    title: "Modules",
    question:
      "Quel est le coefficient du module Programmation Avancée au semestre 1 de la 4IIR ?",
  },
  {
    icon: GraduationCap,
    title: "Masters",
    question: "Quels sont les débouchés du Master MIAGE IA2 ?",
  },
];

export function WelcomeScreen({ firstName }: { firstName: string }) {
  const { sendMessage, isStreaming } = useChat();
  const greeting = firstName ? `Bonjour ${firstName}` : "Bonjour";

  return (
    <div className="mx-auto w-full max-w-3xl px-6 pt-12">
      <h1 className="text-center text-3xl font-bold text-emsi">
        {greeting}, comment puis-je t’aider ?
      </h1>
      <p className="mt-2 mb-8 text-center text-muted">
        Pose une question ou choisis un sujet pour commencer.
      </p>

      <div className="grid gap-4 sm:grid-cols-2">
        {SUGGESTIONS.map(({ icon: Icon, title, question }) => (
          <button
            key={title}
            type="button"
            disabled={isStreaming}
            onClick={() => void sendMessage(question)}
            className="rounded-2xl border border-emerald-100 bg-white p-5 text-left shadow-sm transition hover:-translate-y-1 hover:border-emsi hover:shadow-lg disabled:opacity-60"
          >
            <div className="mb-3 flex items-center gap-3">
              <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-emsi-light text-emsi">
                <Icon size={20} />
              </span>
              <span className="font-bold">{title}</span>
            </div>
            <p className="text-sm text-muted">{question}</p>
            <span className="mt-3 inline-flex items-center gap-1 text-sm font-semibold text-emsi">
              Poser cette question
              <ArrowRight size={14} />
            </span>
          </button>
        ))}
      </div>
    </div>
  );
}
