"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import type { ChatContextValue } from "@/components/chat/chat-provider";
import { ApiError, errorMessage, requestApi } from "@/lib/api-response";
import type { components } from "@/lib/api-schema";
import type { ChatMessage, Conversation, ConversationSummary } from "@/lib/chat-types";
import { streamMockAnswer } from "@/lib/mock-chat";
import { getSettings } from "@/lib/settings";

const CONVERSATIONS_PATH = "/api/conversations";
const TITLE_MAX_LENGTH = 40;

function conversationTitle(text: string): string {
  const title = text.replace(/\s+/g, " ").trim();
  return title.length <= TITLE_MAX_LENGTH
    ? title
    : `${title.slice(0, TITLE_MAX_LENGTH - 1).trimEnd()}…`;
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
  const [demoMessages, setDemoMessages] = useState<Record<string, ChatMessage[]>>({});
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

  function updateDemoAnswer(id: string, answerId: string, changes: Partial<ChatMessage>) {
    setDemoMessages((current) => ({
      ...current,
      [id]: (current[id] ?? []).map((message) =>
        message.id === answerId ? { ...message, ...changes } : message,
      ),
    }));
  }

  async function generateDemoAnswer(id: string, answerId: string) {
    setIsStreaming(true);
    try {
      const result = await streamMockAnswer(
        (partial) => updateDemoAnswer(id, answerId, { content: partial }),
        { stream: getSettings().streamAnswers },
      );
      updateDemoAnswer(id, answerId, { content: result.text, sources: result.sources });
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
    try {
      const { id } = activeConversation ?? await createConversation(content);
      const userMessage: ChatMessage = {
        id: crypto.randomUUID(), role: "user", content, sources: [], editable: true,
      };
      const answer: ChatMessage = { id: crypto.randomUUID(), role: "assistant", content: "", sources: [] };
      setDemoMessages((current) => ({
        ...current,
        [id]: [...(current[id] ?? []), userMessage, answer],
      }));
      await generateDemoAnswer(id, answer.id);
      return true;
    } catch (failure) {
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
    const { id } = activeConversation;
    const previous = demoMessages[id] ?? [];
    const index = previous.findIndex((message) => message.id === messageId && message.editable);
    const question = previous[index];
    const answer = previous[index + 1];
    if (!question || answer?.role !== "assistant") {
      return false;
    }
    if (content === question.content) {
      return true;
    }

    const updated = [...previous];
    updated[index] = { ...question, content };
    updated[index + 1] = { ...answer, content: "", sources: [] };
    setIsMutating(true);
    setError(null);
    setDemoMessages((current) => ({ ...current, [id]: updated }));
    try {
      await generateDemoAnswer(id, answer.id);
      return true;
    } catch (failure) {
      setDemoMessages((current) => ({ ...current, [id]: previous }));
      setError(errorMessage(failure));
      return false;
    } finally {
      setIsMutating(false);
    }
  }

  function removeFromHistory(ids: Set<string>) {
    setConversations((current) => current.filter((item) => !ids.has(item.id)));
    setActiveConversation((current) => current && ids.has(current.id) ? null : current);
    setDemoMessages((current) => Object.fromEntries(
      Object.entries(current).filter(([id]) => !ids.has(id)),
    ));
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
    activeConversation: activeConversation && {
      ...activeConversation,
      messages: [...activeConversation.messages, ...(demoMessages[activeConversation.id] ?? [])],
    },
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
