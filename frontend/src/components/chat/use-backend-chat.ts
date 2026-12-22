"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import type { ChatContextValue } from "@/components/chat/chat-provider";
import { ApiError, errorMessage, requestApi } from "@/lib/api-response";
import type { components } from "@/lib/api-schema";
import type { ChatMessage, Conversation, ConversationSummary } from "@/lib/chat-types";

type MessageExchangeResponse = components["schemas"]["MessageExchangeResponse"];

const CONVERSATIONS_PATH = "/api/conversations";
const TITLE_MAX_LENGTH = 40;

function conversationTitle(text: string): string {
  const title = text.replace(/\s+/g, " ").trim();
  return title.length <= TITLE_MAX_LENGTH
    ? title
    : `${title.slice(0, TITLE_MAX_LENGTH - 1).trimEnd()}…`;
}

function createTempId(): string {
  if (typeof globalThis.crypto?.randomUUID === "function") {
    return globalThis.crypto.randomUUID();
  }
  return `temp-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

async function removeConversation(id: string): Promise<void> {
  try {
    await requestApi<void>(`${CONVERSATIONS_PATH}/${encodeURIComponent(id)}`, {
      method: "DELETE",
    });
  } catch (error) {
    if (!(error instanceof ApiError) || error.status !== 404) {
      throw error;
    }
  }
}

export function useBackendChat(): ChatContextValue {
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [activeConversation, setActiveConversation] = useState<Conversation | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isSelecting, setIsSelecting] = useState(false);
  const [isMutating, setIsMutating] = useState(false);
  const [isStreaming, setIsStreaming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const selection = useRef<AbortController | null>(null);
  const isBusy = isLoading || isSelecting || isMutating;

  const loadHistory = useCallback((signal?: AbortSignal) => {
    return requestApi<components["schemas"]["ConversationSummary"][]>(
        CONVERSATIONS_PATH,
        { signal },
      )
      .then(
        (history) => {
          if (!signal?.aborted) {
            setConversations(history);
          }
        },
        (failure: unknown) => {
          if (!signal?.aborted) {
            setError(errorMessage(failure));
          }
        },
      )
      .finally(() => {
        if (!signal?.aborted) {
          setIsLoading(false);
        }
      });
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void loadHistory(controller.signal);
    return () => {
      controller.abort();
      selection.current?.abort();
    };
  }, [loadHistory]);

  function reloadHistory() {
    setError(null);
    setIsLoading(true);
    void loadHistory();
  }

  function startNewConversation() {
    selection.current?.abort();
    setIsSelecting(false);
    setActiveConversation(null);
    setError(null);
  }

  async function selectConversation(id: string) {
    selection.current?.abort();
    const controller = new AbortController();
    selection.current = controller;
    setError(null);
    setIsSelecting(true);
    try {
      const detail = await requestApi<components["schemas"]["ConversationDetail"]>(
        `${CONVERSATIONS_PATH}/${encodeURIComponent(id)}`,
        { signal: controller.signal },
      );
      if (!controller.signal.aborted) {
        setActiveConversation(detail);
      }
    } catch (failure) {
      if (!controller.signal.aborted) {
        setError(errorMessage(failure));
      }
    } finally {
      if (!controller.signal.aborted) {
        setIsSelecting(false);
      }
    }
  }

  async function createConversation(text: string): Promise<Conversation> {
    const conversation = await requestApi<components["schemas"]["ConversationSummary"]>(
      CONVERSATIONS_PATH,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title: conversationTitle(text) }),
      },
    );
    const detail = { ...conversation, messages: [] };
    setConversations((current) => [conversation, ...current]);
    setActiveConversation(detail);
    return detail;
  }

  async function requestRagExchange(conversationId: string, content: string, messageId?: string): Promise<MessageExchangeResponse> {
    setIsStreaming(true);
    try {
      return await requestApi<MessageExchangeResponse>(
        `${CONVERSATIONS_PATH}/${encodeURIComponent(conversationId)}/messages${messageId ? `/${encodeURIComponent(messageId)}` : ""}`,
        {
          method: messageId ? "PATCH" : "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ content }),
        },
      );
    } finally {
      setIsStreaming(false);
    }
  }

  async function sendMessage(text: string): Promise<boolean> {
    const content = text.trim();
    if (!content || isBusy) {
      return false;
    }
    setIsMutating(true);
    setError(null);
    const optimisticUser: ChatMessage = {
      id: createTempId(),
      role: "user",
      content,
      sources: [],
    };
    const optimisticAssistant: ChatMessage = {
      id: createTempId(),
      role: "assistant",
      content: "",
      sources: [],
    };
    try {
      const target = activeConversation ?? await createConversation(content);
      setActiveConversation((current) =>
        current?.id === target.id
          ? {
              ...current,
              messages: [...current.messages, optimisticUser, optimisticAssistant],
            }
          : current,
      );
      const exchange = await requestRagExchange(target.id, content);
      setActiveConversation((current) =>
        current?.id === target.id
          ? {
              ...current,
              messages: [
                ...current.messages.filter(
                  (msg) =>
                    msg.id !== optimisticUser.id && msg.id !== optimisticAssistant.id,
                ),
                exchange.user_message,
                exchange.assistant_message,
              ],
            }
          : current,
      );
      return true;
    } catch (failure) {
      setActiveConversation((current) =>
        current
          ? {
              ...current,
              messages: current.messages.filter(
                (msg) =>
                  msg.id !== optimisticUser.id && msg.id !== optimisticAssistant.id,
              ),
            }
          : current,
      );
      setError(errorMessage(failure));
      return false;
    } finally {
      setIsMutating(false);
    }
  }

  async function editMessage(messageId: string, text: string): Promise<boolean> {
    const content = text.trim();
    if (!content || !activeConversation || isBusy) {
      return false;
    }
    const target = activeConversation;
    const index = target.messages.findIndex(
      (message) => message.id === messageId && message.role === "user",
    );
    const question = target.messages[index];
    const assistant = target.messages[index + 1];
    if (!question || assistant?.role !== "assistant") {
      return false;
    }
    if (content === question.content) {
      return true;
    }

    function replaceExchange(userMessage: ChatMessage, assistantMessage: ChatMessage) {
      setActiveConversation((current) =>
        current?.id === target.id
          ? {
              ...current,
              messages: current.messages.map((message) => {
                if (message.id === question.id) return userMessage;
                if (message.id === assistant.id) return assistantMessage;
                return message;
              }),
            }
          : current,
      );
    }

    setIsMutating(true);
    setError(null);
    replaceExchange({ ...question, content }, { ...assistant, content: "", sources: [] });
    try {
      const exchange = await requestRagExchange(target.id, content, question.id);
      replaceExchange(exchange.user_message, exchange.assistant_message);
      return true;
    } catch (failure) {
      replaceExchange(question, assistant);
      setError(errorMessage(failure));
      return false;
    } finally {
      setIsMutating(false);
    }
  }

  function removeFromHistory(ids: Set<string>) {
    setConversations((current) => current.filter((item) => !ids.has(item.id)));
    setActiveConversation((current) => current && ids.has(current.id) ? null : current);
  }

  async function renameConversation(id: string, title: string): Promise<boolean> {
    if (isBusy) {
      return false;
    }
    setIsMutating(true);
    setError(null);
    try {
      const summary = await requestApi<components["schemas"]["ConversationSummary"]>(
        `${CONVERSATIONS_PATH}/${encodeURIComponent(id)}`,
        {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ title }),
        },
      );
      setConversations((current) => [summary, ...current.filter((item) => item.id !== id)]);
      setActiveConversation((current) =>
        current?.id === id ? { ...current, title: summary.title } : current,
      );
      return true;
    } catch (failure) {
      setError(errorMessage(failure));
      return false;
    } finally {
      setIsMutating(false);
    }
  }

  async function deleteConversation(id: string): Promise<boolean> {
    if (isBusy) {
      return false;
    }
    setIsMutating(true);
    setError(null);
    try {
      await removeConversation(id);
      removeFromHistory(new Set([id]));
      return true;
    } catch (failure) {
      setError(errorMessage(failure));
      return false;
    } finally {
      setIsMutating(false);
    }
  }

  async function clearConversations() {
    setIsMutating(true);
    setError(null);
    try {
      const results = await Promise.allSettled(
        conversations.map(async ({ id }) => {
          await removeConversation(id);
          return id;
        }),
      );
      const removed = results.flatMap((result) =>
        result.status === "fulfilled" ? [result.value] : [],
      );
      removeFromHistory(new Set(removed));
      if (removed.length !== conversations.length) {
        setError("Certaines conversations n’ont pas pu être supprimées.");
      }
    } finally {
      setIsMutating(false);
    }
  }

  return {
    conversations,
    activeConversation,
    isLoading,
    isBusy,
    isStreaming,
    error,
    reloadHistory,
    startNewConversation,
    selectConversation,
    sendMessage,
    editMessage,
    renameConversation,
    deleteConversation,
    clearConversations,
  };
}
