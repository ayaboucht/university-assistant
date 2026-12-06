"use client";

import { Check, Copy, FileText, GraduationCap, User } from "lucide-react";
import { useState } from "react";

import type { ChatMessage, Source } from "@/lib/chat-types";
import { useSettings } from "@/lib/settings";

const COPIED_DURATION_MS = 1500;

interface MessageItemProps {
  message: ChatMessage;
  isStreaming: boolean;
}

function SourcesPanel({ sources }: { sources: Source[] }) {
  const { openSources } = useSettings();

  return (
    <details
      open={openSources}
      className="mt-3 rounded-xl border border-emerald-100 bg-gray-50 px-3 py-2 text-sm"
    >
      <summary className="flex cursor-pointer items-center gap-2 font-semibold text-emsi">
        <FileText size={16} />
        Sources ({sources.length})
      </summary>
      <ul className="mt-2 space-y-2">
        {sources.map((source) => (
          <li key={`${source.document_id}-${source.page}-${source.excerpt}`}>
            <p className="font-semibold">
              {source.document_name}
              {source.page !== null && `, page ${source.page}`}
            </p>
            <p className="text-muted">{source.excerpt}</p>
          </li>
        ))}
      </ul>
    </details>
  );
}

function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), COPIED_DURATION_MS);
    } catch {
      // Presse-papiers indisponible : on ne fait rien.
    }
  }

  return (
    <button
      type="button"
      onClick={handleCopy}
      className="mt-3 flex items-center gap-1 rounded-lg px-2 py-1 text-xs font-semibold text-muted transition hover:bg-emsi-light hover:text-emsi"
    >
      {copied ? <Check size={14} /> : <Copy size={14} />}
      {copied ? "Copié" : "Copier"}
    </button>
  );
}

export function MessageItem({ message, isStreaming }: MessageItemProps) {
  const { textSize } = useSettings();
  const isUser = message.role === "user";
  const isThinking = !isUser && isStreaming && message.content === "";
  const canCopy = !isUser && !isStreaming && message.content !== "";

  return (
    <div
      className={`flex items-start gap-3 rounded-2xl border p-4 shadow-sm ${
        isUser ? "border-emerald-200 bg-emsi-light" : "border-emerald-100 bg-white"
      }`}
    >
      <span
        className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg text-white ${
          isUser ? "bg-emsi" : "bg-emsi-dark"
        }`}
      >
        {isUser ? <User size={18} /> : <GraduationCap size={18} />}
      </span>
      <div className="min-w-0 flex-1">
        {isThinking ? (
          <p className="text-sm text-muted">Recherche dans les documents…</p>
        ) : (
          <p
            className={`leading-relaxed whitespace-pre-wrap ${
              textSize === "large" ? "text-lg" : "text-base"
            }`}
          >
            {message.content}
          </p>
        )}
        {message.sources.length > 0 && <SourcesPanel sources={message.sources} />}
        {canCopy && <CopyButton text={message.content} />}
      </div>
    </div>
  );
}
