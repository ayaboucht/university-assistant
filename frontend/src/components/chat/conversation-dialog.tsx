"use client";

import { Pencil, Trash2 } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";

import type { ConversationSummary } from "@/lib/chat-types";

const TITLE_MAX_LENGTH = 120;

export type ConversationAction = "rename" | "delete";

interface ConversationDialogProps {
  action: ConversationAction;
  conversation: ConversationSummary;
  isBusy: boolean;
  error: string | null;
  onConfirm: (title: string) => Promise<boolean>;
  onDismiss: () => void;
}

export function ConversationDialog({
  action, conversation, isBusy, error, onConfirm, onDismiss,
}: ConversationDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const [title, setTitle] = useState(conversation.title);
  const [attempted, setAttempted] = useState(false);
  const isRename = action === "rename";
  const heading = isRename ? "Renommer la conversation" : "Supprimer la conversation";
  const Icon = isRename ? Pencil : Trash2;

  useEffect(() => {
    dialogRef.current?.showModal();
  }, []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setAttempted(true);
    if (await onConfirm(title.trim())) {
      onDismiss();
    }
  }

  return (
    <dialog
      ref={dialogRef}
      data-surface="panel"
      aria-labelledby="conversation-dialog-title"
      onCancel={(event) => {
        event.preventDefault();
        if (!isBusy) onDismiss();
      }}
      className="m-auto w-[calc(100%-2rem)] max-w-sm rounded-2xl border border-emerald-100 bg-white p-5 text-foreground backdrop:bg-slate-950/45"
    >
      <form onSubmit={submit} className="space-y-4">
        <div className="flex items-center gap-3">
          <span className={`rounded-xl p-2 ${isRename ? "bg-emsi-light text-emsi-dark" : "bg-red-50 text-red-700"}`}>
            <Icon size={18} aria-hidden="true" />
          </span>
          <h2 id="conversation-dialog-title" className="text-lg font-bold">{heading}</h2>
        </div>
        {isRename ? (
          <label className="block text-sm font-semibold">
            Nouveau titre
            <input
              data-surface="inset"
              value={title}
              onChange={(event) => setTitle(event.target.value)}
              maxLength={TITLE_MAX_LENGTH}
              required
              className="mt-1 w-full rounded-xl border border-emerald-200 px-3 py-2 font-normal outline-emsi"
            />
          </label>
        ) : (
          <p className="text-sm text-muted">
            La conversation <strong className="break-words">« {conversation.title} »</strong> et ses messages seront supprimés définitivement.
          </p>
        )}
        {attempted && error && <p role="alert" className="text-sm text-red-700">{error}</p>}
        <div className="flex flex-wrap justify-end gap-2">
          <button type="button" disabled={isBusy} onClick={onDismiss} className="rounded-xl px-3 py-2 text-sm font-semibold hover:bg-gray-100">
            Annuler
          </button>
          <button
            type="submit"
            data-surface={isRename ? "primary" : undefined}
            disabled={isBusy || (isRename && (!title.trim() || title.trim() === conversation.title))}
            className={`rounded-xl px-4 py-2 text-sm font-semibold text-white transition disabled:opacity-50 ${isRename ? "bg-emsi hover:bg-emsi-dark" : "bg-red-700 hover:bg-red-800"}`}
          >
            {isRename ? "Enregistrer" : "Supprimer"}
          </button>
        </div>
      </form>
    </dialog>
  );
}
