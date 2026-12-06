"use client";

import {
  createContext,
  useCallback,
  useContext,
  useState,
  type ReactNode,
} from "react";

import { useBackendChat } from "@/components/chat/use-backend-chat";
import type { ChatMessage, Conversation, ConversationSummary } from "@/lib/chat-types";
import { streamMockAnswer } from "@/lib/mock-chat";
import { getSettings } from "@/lib/settings";

const TITLE_MAX_LENGTH = 40;

interface ChatHistory {
  conversations: ConversationSummary[];
  activeConversation: Conversation | null;
  startNewConversation: () => void;
  selectConversation: (id: string) => void | Promise<void>;
  deleteConversation: (id: string) => void | Promise<void>;
  clearConversations: () => void | Promise<void>;
}

interface MockChatContext extends ChatHistory {
  mode: "mock";
  isStreaming: boolean;
  sendMessage: (text: string) => Promise<void>;
}

export interface BackendChatContext extends ChatHistory {
  mode: "backend";
  isLoading: boolean;
  isBusy: boolean;
  error: string | null;
  reloadHistory: () => void;
  createConversation: (title: string) => Promise<boolean>;
}

type ChatContextValue = MockChatContext | BackendChatContext;

const ChatContext = createContext<ChatContextValue | null>(null);

function makeTitle(text: string): string {
  const title = text.replace(/\s+/g, " ").trim();
  if (title.length <= TITLE_MAX_LENGTH) {
    return title;
  }
  return `${title.slice(0, TITLE_MAX_LENGTH - 1).trimEnd()}…`;
}

function MockChatProvider({ children }: { children: ReactNode }) {
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [isStreaming, setIsStreaming] = useState(false);

  const activeConversation =
    conversations.find((conversation) => conversation.id === activeId) ?? null;

  const updateMessage = useCallback(
    (
      conversationId: string,
      messageId: string,
      changes: Partial<ChatMessage>,
    ) => {
      setConversations((current) =>
        current.map((conversation) =>
          conversation.id !== conversationId
            ? conversation
            : {
                ...conversation,
                messages: conversation.messages.map((message) =>
                  message.id === messageId
                    ? { ...message, ...changes }
                    : message,
                ),
              },
        ),
      );
    },
    [],
  );

  const sendMessage = useCallback(
    async (text: string) => {
      const content = text.trim();
      if (!content || isStreaming) {
        return;
      }

      const conversationId = activeId ?? crypto.randomUUID();
      const assistantId = crypto.randomUUID();
      const userMessage: ChatMessage = {
        id: crypto.randomUUID(),
        role: "user",
        content,
        sources: [],
      };
      const assistantMessage: ChatMessage = {
        id: assistantId,
        role: "assistant",
        content: "",
        sources: [],
      };

      setConversations((current) => {
        const exists = current.some((c) => c.id === conversationId);
        if (!exists) {
          return [
            {
              id: conversationId,
              title: makeTitle(content),
              messages: [userMessage, assistantMessage],
            },
            ...current,
          ];
        }
        return current.map((conversation) =>
          conversation.id === conversationId
            ? {
                ...conversation,
                messages: [
                  ...conversation.messages,
                  userMessage,
                  assistantMessage,
                ],
              }
            : conversation,
        );
      });
      setActiveId(conversationId);
      setIsStreaming(true);

      try {
        const answer = await streamMockAnswer(
          (partialText) =>
            updateMessage(conversationId, assistantId, {
              content: partialText,
            }),
          { stream: getSettings().streamAnswers },
        );
        updateMessage(conversationId, assistantId, {
          content: answer.text,
          sources: answer.sources,
        });
      } finally {
        setIsStreaming(false);
      }
    },
    [activeId, isStreaming, updateMessage],
  );

  const deleteConversation = useCallback(
    (id: string) => {
      setConversations((current) => current.filter((c) => c.id !== id));
      if (activeId === id) {
        setActiveId(null);
      }
    },
    [activeId],
  );

  const clearConversations = useCallback(() => {
    setConversations([]);
    setActiveId(null);
  }, []);

  const value: MockChatContext = {
    mode: "mock",
    conversations,
    activeConversation,
    isStreaming,
    startNewConversation: () => setActiveId(null),
    selectConversation: setActiveId,
    deleteConversation,
    clearConversations,
    sendMessage,
  };

  return <ChatContext.Provider value={value}>{children}</ChatContext.Provider>;
}

function BackendChatProvider({ children }: { children: ReactNode }) {
  return <ChatContext.Provider value={useBackendChat()}>{children}</ChatContext.Provider>;
}

export function ChatProvider({
  children,
  mockMode,
}: {
  children: ReactNode;
  mockMode: boolean;
}) {
  return mockMode ? (
    <MockChatProvider>{children}</MockChatProvider>
  ) : (
    <BackendChatProvider>{children}</BackendChatProvider>
  );
}

export function useChat(): ChatContextValue {
  const context = useContext(ChatContext);
  if (!context) {
    throw new Error("useChat doit être utilisé dans un ChatProvider.");
  }
  return context;
}
