"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import type { BackendChatContext } from "@/components/chat/chat-provider";
import { ApiError, errorMessage, requestApi } from "@/lib/api-response";
import type { components } from "@/lib/api-schema";
import type { Conversation, ConversationSummary } from "@/lib/chat-types";

const CONVERSATIONS_PATH = "/api/conversations";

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

export function useBackendChat(): BackendChatContext {
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [activeConversation, setActiveConversation] = useState<Conversation | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isSelecting, setIsSelecting] = useState(false);
  const [isMutating, setIsMutating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const selection = useRef<AbortController | null>(null);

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

  async function createConversation(title: string): Promise<boolean> {
    setIsMutating(true);
    setError(null);
    try {
      const conversation = await requestApi<components["schemas"]["ConversationSummary"]>(
        CONVERSATIONS_PATH,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ title }),
        },
      );
      setConversations((current) => [conversation, ...current]);
      setActiveConversation({ ...conversation, messages: [] });
      return true;
    } catch (failure) {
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

  async function deleteConversation(id: string) {
    setIsMutating(true);
    setError(null);
    try {
      await removeConversation(id);
      removeFromHistory(new Set([id]));
    } catch (failure) {
      setError(errorMessage(failure));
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
    mode: "backend",
    conversations,
    activeConversation,
    isLoading,
    isBusy: isLoading || isSelecting || isMutating,
    error,
    reloadHistory,
    startNewConversation,
    selectConversation,
    createConversation,
    deleteConversation,
    clearConversations,
  };
}
