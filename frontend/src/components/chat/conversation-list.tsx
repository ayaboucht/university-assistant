"use client";

import { Ellipsis, MessageSquare, Pencil, Plus, Trash2 } from "lucide-react";
import { usePathname, useRouter } from "next/navigation";
import { useRef, useState, type MouseEvent } from "react";

import { useChat } from "@/components/chat/chat-provider";
import { ConversationDialog, type ConversationAction } from "@/components/chat/conversation-dialog";
import type { ConversationSummary } from "@/lib/chat-types";

const CHAT_PATH = "/chat";
const MENU_WIDTH = 176;
const MENU_HEIGHT = 98;
const MENU_GAP = 6;
const MENU_ITEM = "flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-left text-sm font-medium";

interface OpenMenu {
  conversation: ConversationSummary;
  top: number;
  left: number;
}

export function ConversationList() {
  const router = useRouter();
  const pathname = usePathname();
  const chat = useChat();
  const {
    conversations,
    activeConversation,
    startNewConversation,
    selectConversation,
    renameConversation,
    deleteConversation,
  } = chat;
  const busy = chat.isBusy;
  const popover = useRef<HTMLDivElement>(null);
  const menuTrigger = useRef<HTMLButtonElement>(null);
  const [menu, setMenu] = useState<OpenMenu | null>(null);
  const [dialog, setDialog] = useState<{
    action: ConversationAction;
    conversation: ConversationSummary;
  } | null>(null);

  function goToChat() {
    if (pathname !== CHAT_PATH) {
      router.push(CHAT_PATH);
    }
  }

  function openMenu(event: MouseEvent<HTMLButtonElement>, conversation: ConversationSummary) {
    const anchor = event.currentTarget;
    const isOpen = popover.current?.matches(":popover-open");
    if (isOpen && menu?.conversation.id === conversation.id) {
      popover.current?.hidePopover();
      return;
    }
    const rect = anchor.getBoundingClientRect();
    const top = rect.bottom + MENU_GAP + MENU_HEIGHT < window.innerHeight
      ? rect.bottom + MENU_GAP
      : rect.top - MENU_HEIGHT - MENU_GAP;
    menuTrigger.current = anchor;
    setMenu({ conversation, top, left: Math.max(MENU_GAP, rect.right - MENU_WIDTH) });
    if (!isOpen) {
      popover.current?.showPopover();
    }
  }

  function chooseAction(action: ConversationAction) {
    if (menu) {
      setDialog({ action, conversation: menu.conversation });
      popover.current?.hidePopover();
    }
  }

  return (
    <div className="mt-6 flex min-h-0 flex-1 flex-col">
      <button
        type="button"
        data-surface="sidebar-control"
        disabled={busy}
        onClick={() => {
          startNewConversation();
          goToChat();
        }}
        className="flex w-full items-center justify-center gap-2 rounded-xl border border-white/30 bg-white/10 px-3 py-2.5 text-sm font-semibold transition hover:bg-white/20 disabled:opacity-50"
      >
        <Plus size={16} />
        Nouvelle conversation
      </button>

      <p className="mt-5 mb-2 px-1 text-xs font-semibold tracking-wide text-white/60 uppercase">
        Conversations
      </p>
      {chat.isLoading && (
        <p role="status" className="px-3 py-2 text-sm text-white/80">Chargement de l’historique…</p>
      )}

      {!chat.isLoading && conversations.length === 0 && (
        <p className="px-1 py-2 text-xs text-white/70">Aucune conversation</p>
      )}
      <ul
        aria-label="Historique des conversations"
        data-scroll-region="history"
        onScroll={() => {
          if (popover.current?.matches(":popover-open")) popover.current.hidePopover();
        }}
        className="min-h-0 flex-1 space-y-1 overflow-y-auto"
      >
        {conversations.map((conversation) => {
          const isActive = conversation.id === activeConversation?.id;
          return (
            <li
              key={conversation.id}
              className={`flex items-center gap-1 rounded-lg border ${
                isActive ? "border-white/20 bg-white/15" : "border-transparent hover:bg-white/10"
              }`}
            >
              <button
                type="button"
                disabled={busy}
                aria-current={isActive ? "true" : undefined}
                title={conversation.title}
                onClick={() => {
                  void selectConversation(conversation.id);
                  goToChat();
                }}
                className="flex min-w-0 flex-1 items-center gap-2.5 px-2 py-2 text-left text-sm"
              >
                <MessageSquare size={14} aria-hidden="true" className="shrink-0 text-emerald-100/80" />
                <span className="truncate">{conversation.title}</span>
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={(event) => openMenu(event, conversation)}
                aria-label={`Options de ${conversation.title}`}
                aria-controls="conversation-actions"
                aria-expanded={menu?.conversation.id === conversation.id}
                className="mr-1 shrink-0 rounded-md p-2 text-emerald-100 transition hover:bg-white/20 hover:text-white focus-visible:outline-white"
              >
                <Ellipsis size={16} aria-hidden="true" />
              </button>
            </li>
          );
        })}
      </ul>
      <div
        ref={popover}
        id="conversation-actions"
        popover="auto"
        data-surface="panel"
        aria-label="Actions de la conversation"
        onToggle={(event) => {
          if (event.newState === "closed") {
            setMenu(null);
          } else {
            event.currentTarget.querySelector("button")?.focus();
          }
        }}
        style={{ position: "fixed", inset: "auto", top: menu?.top, left: menu?.left, width: MENU_WIDTH }}
        className="m-0 rounded-xl border border-emerald-100 bg-white p-1.5 text-foreground"
      >
        <button type="button" onClick={() => chooseAction("rename")} className={`${MENU_ITEM} hover:bg-emsi-light hover:text-emsi-dark`}>
          <Pencil size={15} aria-hidden="true" />
          Renommer
        </button>
        <button type="button" onClick={() => chooseAction("delete")} className={`${MENU_ITEM} text-red-700 hover:bg-red-50`}>
          <Trash2 size={15} aria-hidden="true" />
          Supprimer
        </button>
      </div>
      {dialog && (
        <ConversationDialog
          action={dialog.action}
          conversation={dialog.conversation}
          isBusy={busy}
          error={chat.error}
          onConfirm={(title) => dialog.action === "rename"
            ? renameConversation(dialog.conversation.id, title)
            : deleteConversation(dialog.conversation.id)}
          onDismiss={() => {
            setDialog(null);
            menuTrigger.current?.focus();
          }}
        />
      )}
    </div>
  );
}
