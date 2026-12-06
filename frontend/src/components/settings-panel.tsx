"use client";

import { Trash2 } from "lucide-react";
import { useState, type ReactNode } from "react";

import { useChat } from "@/components/chat/chat-provider";
import { updateSettings, useSettings, type TextSize } from "@/lib/settings";

const TEXT_SIZES: { value: TextSize; label: string }[] = [
  { value: "normal", label: "Normal" },
  { value: "large", label: "Grand" },
];

function SettingsCard({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
  return (
    <section data-surface="panel" className="rounded-3xl border border-emerald-100 bg-white p-6">
      <h2 className="text-lg font-bold">{title}</h2>
      <div className="mt-2 divide-y divide-gray-100">{children}</div>
    </section>
  );
}

interface ToggleRowProps {
  label: string;
  description: string;
  checked: boolean;
  onChange: (value: boolean) => void;
}

function ToggleRow({ label, description, checked, onChange }: ToggleRowProps) {
  return (
    <div className="flex items-center justify-between gap-4 py-4">
      <div>
        <p className="font-semibold">{label}</p>
        <p className="text-sm text-muted">{description}</p>
      </div>
      <button
        type="button"
        role="switch"
        data-surface="inset"
        aria-checked={checked}
        aria-label={label}
        onClick={() => onChange(!checked)}
        className={`relative h-6 w-11 shrink-0 rounded-full transition ${
          checked ? "bg-emsi" : "bg-gray-300"
        }`}
      >
        <span
          className={`absolute top-0.5 left-0.5 h-5 w-5 rounded-full bg-white shadow transition-transform ${
            checked ? "translate-x-5" : "translate-x-0"
          }`}
        />
      </button>
    </div>
  );
}

export function SettingsPanel() {
  const settings = useSettings();
  const chat = useChat();
  const { conversations, clearConversations } = chat;
  const busy = chat.isBusy;
  const [isConfirming, setIsConfirming] = useState(false);

  function handleClear() {
    void clearConversations();
    setIsConfirming(false);
  }

  return (
    <div className="space-y-6">
      <SettingsCard title="Affichage">
        <div className="flex items-center justify-between gap-4 py-4">
          <div>
            <p className="font-semibold">Taille du texte des messages</p>
            <p className="text-sm text-muted">
              Agrandis le texte pour lire plus confortablement.
            </p>
          </div>
          <div
            role="radiogroup"
            aria-label="Taille du texte"
            data-surface="inset"
            className="flex shrink-0 rounded-xl bg-gray-100 p-1"
          >
            {TEXT_SIZES.map(({ value, label }) => (
              <button
                key={value}
                type="button"
                role="radio"
                aria-checked={settings.textSize === value}
                onClick={() => updateSettings({ textSize: value })}
                className={`rounded-lg px-3 py-1 text-sm font-semibold transition ${
                  settings.textSize === value
                    ? "bg-white text-emsi shadow-sm"
                    : "text-muted hover:text-emsi"
                }`}
              >
                {label}
              </button>
            ))}
          </div>
        </div>
      </SettingsCard>

      <SettingsCard title="Réponses">
        <ToggleRow
          label="Afficher la réponse progressivement"
          description="La réponse s’écrit au fur et à mesure, au lieu d’apparaître d’un coup."
          checked={settings.streamAnswers}
          onChange={(value) => updateSettings({ streamAnswers: value })}
        />
        <ToggleRow
          label="Ouvrir les sources automatiquement"
          description="Les documents utilisés pour répondre sont affichés sans cliquer."
          checked={settings.openSources}
          onChange={(value) => updateSettings({ openSources: value })}
        />
      </SettingsCard>

      <SettingsCard title="Données">
        {chat.error && (
          <p role="alert" className="py-3 text-sm text-red-700">{chat.error}</p>
        )}
        <div className="flex items-center justify-between gap-4 py-4">
          <div>
            <p className="font-semibold">Effacer mes conversations</p>
            <p className="text-sm text-muted">
              {conversations.length === 0
                ? "Tu n’as aucune conversation pour le moment."
                : `${conversations.length} conversation(s) seront supprimées.`}
            </p>
          </div>
          {isConfirming ? (
            <div className="flex shrink-0 gap-2">
              <button
                type="button"
                onClick={() => setIsConfirming(false)}
                className="rounded-xl border border-gray-300 px-3 py-2 text-sm font-semibold text-muted transition hover:bg-gray-50"
              >
                Annuler
              </button>
              <button
                type="button"
                onClick={handleClear}
                disabled={busy}
                className="rounded-xl bg-red-600 px-3 py-2 text-sm font-semibold text-white transition hover:bg-red-700"
              >
                Confirmer
              </button>
            </div>
          ) : (
            <button
              type="button"
              disabled={busy || conversations.length === 0}
              onClick={() => setIsConfirming(true)}
              className="flex shrink-0 items-center gap-2 rounded-xl border border-red-200 px-3 py-2 text-sm font-semibold text-red-600 transition hover:bg-red-50 disabled:cursor-not-allowed disabled:opacity-40"
            >
              <Trash2 size={16} />
              Effacer
            </button>
          )}
        </div>
      </SettingsCard>
    </div>
  );
}
