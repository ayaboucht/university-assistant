"use client";

import { Check, Copy, FileText, GraduationCap, Pencil, User } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";

import type { ChatMessage, Source } from "@/lib/chat-types";
import { useSettings } from "@/lib/settings";

const COPIED_DURATION_MS = 1500;
const MESSAGE_ACTION =
  "inline-flex items-center gap-1.5 rounded-lg px-2 py-1 text-xs font-semibold text-muted transition hover:bg-white hover:text-emsi-dark disabled:opacity-50";

interface MessageItemProps {
  message: ChatMessage;
  isStreaming: boolean;
  isBusy: boolean;
  onEdit?: (text: string) => Promise<boolean>;
}

function SourcesPanel({ sources }: { sources: Source[] }) {
  const { openSources } = useSettings();

  return (
    <details
      open={openSources}
      data-surface="inset"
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
  const [feedback, setFeedback] = useState<"copied" | "failed" | null>(null);

  useEffect(() => {
    if (feedback) {
      const timer = window.setTimeout(() => setFeedback(null), COPIED_DURATION_MS);
      return () => window.clearTimeout(timer);
    }
  }, [feedback]);

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(text);
      setFeedback("copied");
    } catch {
      setFeedback("failed");
    }
  }

  const copied = feedback === "copied";
  return (
    <button
      type="button"
      onClick={handleCopy}
      title="Copier le message"
      className={MESSAGE_ACTION}
    >
      {copied ? <Check size={14} aria-hidden="true" /> : <Copy size={14} aria-hidden="true" />}
      <span aria-live="polite">
        {copied ? "Copié" : feedback === "failed" ? "Copie indisponible" : "Copier"}
      </span>
    </button>
  );
}

export function MessageItem({ message, isStreaming, isBusy, onEdit }: MessageItemProps) {
  const { textSize } = useSettings();
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState("");
  const editor = useRef<HTMLTextAreaElement>(null);
  const isUser = message.role === "user";
  const isThinking = !isUser && isStreaming && message.content === "";
  const canCopy = message.content !== "" && (isUser || !isStreaming);

  useEffect(() => {
    if (editing) editor.current?.focus();
  }, [editing]);

  async function submitEdit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (isBusy || !onEdit || !draft.trim()) {
      return;
    }
    setEditing(false);
    if (!(await onEdit(draft))) {
      setEditing(true);
    }
  }

  return (
    <div
      data-surface="message"
      data-message-role={message.role}
      className={`flex items-start gap-3 rounded-2xl border p-3 sm:p-4 ${
        isUser
          ? "ml-auto max-w-[88%] flex-row-reverse border-emerald-200 bg-emsi-light sm:max-w-[78%]"
          : "mr-auto max-w-[94%] border-emerald-100 bg-white"
      } ${
        editing ? "w-full" : "w-fit"
      }`}
    >
      <span
        data-surface="tile"
        className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg text-white ${
          isUser ? "bg-emsi" : "bg-emsi-dark"
        }`}
      >
        {isUser ? <User size={18} /> : <GraduationCap size={18} />}
      </span>
      <div className="min-w-0 flex-1">
        {editing ? (
          <form onSubmit={submitEdit} className="space-y-2">
            <label className="block text-sm font-semibold">
              Modifier ta question
              <textarea
                ref={editor}
                data-surface="inset"
                value={draft}
                onChange={(event) => setDraft(event.target.value)}
                rows={3}
                className="mt-1 w-full resize-y rounded-xl border border-emerald-200 bg-white px-3 py-2 font-normal outline-emsi"
              />
            </label>
            <div className="flex flex-wrap justify-end gap-2">
              <button type="button" onClick={() => setEditing(false)} className="rounded-lg px-3 py-1.5 text-sm font-semibold hover:bg-white">
                Annuler
              </button>
              <button
                type="submit"
                data-surface="primary"
                disabled={isBusy || !draft.trim() || draft.trim() === message.content}
                className="rounded-lg bg-emsi px-3 py-1.5 text-sm font-semibold text-white hover:bg-emsi-dark disabled:opacity-50"
              >
                Enregistrer et relancer
              </button>
            </div>
          </form>
        ) : isThinking ? (
          <p className="text-sm text-muted">Recherche dans les documents…</p>
        ) : (
          <p
            className={`leading-relaxed wrap-break-word whitespace-pre-wrap ${
              textSize === "large" ? "text-lg" : "text-base"
            }`}
          >
            {message.content}
          </p>
        )}
        {message.sources.length > 0 && <SourcesPanel sources={message.sources} />}
        {!editing && (canCopy || onEdit) && (
          <div className={`mt-2 flex flex-wrap items-center gap-1 ${isUser ? "justify-end" : ""}`}>
            {canCopy && <CopyButton text={message.content} />}
            {onEdit && (
              <button
                type="button"
                className={MESSAGE_ACTION}
                disabled={isBusy}
                title="Modifier la question"
                onClick={() => {
                  setDraft(message.content);
                  setEditing(true);
                }}
              >
                <Pencil size={14} aria-hidden="true" />
                Modifier
              </button>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
