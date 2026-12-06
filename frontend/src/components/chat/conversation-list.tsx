"use client";

import { Plus, Trash2 } from "lucide-react";
import { usePathname, useRouter } from "next/navigation";

import { useChat } from "@/components/chat/chat-provider";

const CHAT_PATH = "/chat";

export function ConversationList() {
  const router = useRouter();
  const pathname = usePathname();
  const chat = useChat();
  const {
    conversations,
    activeConversation,
    startNewConversation,
    selectConversation,
    deleteConversation,
  } = chat;
  const busy = chat.mode === "backend" && chat.isBusy;

  function goToChat() {
    if (pathname !== CHAT_PATH) {
      router.push(CHAT_PATH);
    }
  }

  return (
    <div className="mt-6 flex min-h-0 flex-1 flex-col">
      <button
        type="button"
        disabled={busy}
        onClick={() => {
          startNewConversation();
          goToChat();
        }}
        className="flex w-full items-center justify-center gap-2 rounded-xl border border-white/40 px-3 py-2 text-sm font-semibold transition hover:bg-white/15 disabled:opacity-50"
      >
        <Plus size={16} />
        Nouvelle conversation
      </button>

      <p className="mt-5 mb-2 px-1 text-xs font-semibold tracking-wide text-white/60 uppercase">
        Conversations
      </p>
      {chat.mode === "backend" && chat.isLoading && (
        <p role="status" className="px-3 py-2 text-sm text-white/80">Chargement de l’historique…</p>
      )}

      <ul className="min-h-0 flex-1 space-y-1 overflow-y-auto">
        {conversations.map((conversation) => {
          const isActive = conversation.id === activeConversation?.id;
          return (
            <li
              key={conversation.id}
              className={`group flex items-center rounded-lg ${
                isActive ? "bg-white/20" : "hover:bg-white/10"
              }`}
            >
              <button
                type="button"
                disabled={busy}
                onClick={() => {
                  void selectConversation(conversation.id);
                  goToChat();
                }}
                className="min-w-0 flex-1 truncate px-3 py-2 text-left text-sm"
              >
                {conversation.title}
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() => void deleteConversation(conversation.id)}
                aria-label="Supprimer cette conversation"
                className="mr-2 rounded p-1 text-white/60 opacity-0 transition group-hover:opacity-100 hover:text-white focus:opacity-100"
              >
                <Trash2 size={14} />
              </button>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
