"use client";

import { useState, type FormEvent } from "react";

import type { BackendChatContext } from "@/components/chat/chat-provider";
import { MessageItem } from "@/components/chat/message-item";

export function BackendChatView({
  firstName,
  chat,
}: {
  firstName: string;
  chat: BackendChatContext;
}) {
  const [title, setTitle] = useState("");
  const conversation = chat.activeConversation;

  async function handleCreate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const value = title.trim();
    if (value && !chat.isBusy && (await chat.createConversation(value))) {
      setTitle("");
    }
  }

  return (
    <section className="mx-auto w-full max-w-3xl space-y-6 px-6 py-10">
      {chat.error && (
        <div role="alert" className="flex flex-wrap items-center gap-3 rounded-xl bg-red-50 p-4 text-sm text-red-800">
          <span>{chat.error}</span>
          <button type="button" onClick={chat.reloadHistory} disabled={chat.isBusy} className="font-semibold underline">
            Actualiser l’historique
          </button>
        </div>
      )}
      {conversation ? (
        <>
          <h1 className="text-3xl font-bold break-words text-emsi">{conversation.title}</h1>
          {conversation.messages.length === 0 ? (
            <p className="text-muted">Cette conversation est vide.</p>
          ) : (
            <div className="space-y-3">
              {conversation.messages.map((message) => (
                <MessageItem key={message.id} message={message} isStreaming={false} />
              ))}
            </div>
          )}
        </>
      ) : (
        <div className="rounded-3xl border border-emerald-100 bg-white p-6 shadow-sm sm:p-8">
          <h1 className="text-3xl font-bold text-emsi">{firstName ? `Bonjour ${firstName}` : "Bonjour"}</h1>
          <form onSubmit={handleCreate} className="mt-6 space-y-3">
            <label htmlFor="conversation-title" className="block text-sm font-semibold">
              Titre de la conversation
            </label>
            <div className="flex flex-col gap-2 sm:flex-row">
              <input
                id="conversation-title"
                value={title}
                onChange={(event) => setTitle(event.target.value)}
                className="min-w-0 flex-1 rounded-xl border border-gray-300 px-3 py-2 outline-emsi"
                required
              />
              <button
                type="submit"
                disabled={!title.trim() || chat.isBusy}
                className="rounded-xl bg-emsi px-4 py-2 font-semibold text-white hover:bg-emsi-dark disabled:opacity-50"
              >
                Créer la conversation
              </button>
            </div>
          </form>
        </div>
      )}
      <p className="text-sm text-muted">L’envoi de questions sera disponible après l’intégration du RAG.</p>
    </section>
  );
}
