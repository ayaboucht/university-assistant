"use client";

import { createContext, useContext, type ReactNode } from "react";

import { useBackendChat } from "@/components/chat/use-backend-chat";
import type { Conversation, ConversationSummary } from "@/lib/chat-types";

export interface ChatContextValue {
  conversations: ConversationSummary[];
  activeConversation: Conversation | null;
  isLoading: boolean;
  isBusy: boolean;
  isStreaming: boolean;
  error: string | null;
  reloadHistory: () => void;
  startNewConversation: () => void;
  selectConversation: (id: string) => Promise<void>;
  renameConversation: (id: string, title: string) => Promise<boolean>;
  deleteConversation: (id: string) => Promise<boolean>;
  clearConversations: () => Promise<void>;
  sendMessage: (text: string) => Promise<boolean>;
  editMessage: (id: string, text: string) => Promise<boolean>;
}

const ChatContext = createContext<ChatContextValue | null>(null);

export function ChatProvider({ children }: { children: ReactNode }) {
  const chat = useBackendChat();
  return <ChatContext.Provider value={chat}>{children}</ChatContext.Provider>;
}

export function useChat(): ChatContextValue {
  const context = useContext(ChatContext);
  if (!context) {
    throw new Error("useChat doit être utilisé dans un ChatProvider.");
  }
  return context;
}
