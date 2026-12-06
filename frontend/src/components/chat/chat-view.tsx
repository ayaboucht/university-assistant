"use client";

import { ArrowUp } from "lucide-react";
import {
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type KeyboardEvent,
} from "react";

import { BackendChatView } from "@/components/chat/backend-chat-view";
import { useChat } from "@/components/chat/chat-provider";
import { MessageItem } from "@/components/chat/message-item";
import { WelcomeScreen } from "@/components/chat/welcome-screen";
import type { Conversation } from "@/lib/chat-types";

const DISCLAIMER =
  "L’assistant peut se tromper. " +
  "Vérifie les informations importantes dans les documents officiels.";

export function ChatView({ firstName }: { firstName: string }) {
  const chat = useChat();
  if (chat.mode === "backend") {
    return <BackendChatView firstName={firstName} chat={chat} />;
  }
  return (
    <MockChatView
      firstName={firstName}
      activeConversation={chat.activeConversation}
      isStreaming={chat.isStreaming}
      sendMessage={chat.sendMessage}
    />
  );
}

function MockChatView({
  firstName,
  activeConversation,
  isStreaming,
  sendMessage,
}: {
  firstName: string;
  activeConversation: Conversation | null;
  isStreaming: boolean;
  sendMessage: (text: string) => Promise<void>;
}) {
  const [draft, setDraft] = useState("");
  const bottomRef = useRef<HTMLDivElement>(null);
  const messages = activeConversation?.messages;

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ block: "end" });
  }, [messages]);

  function submit() {
    const text = draft.trim();
    if (!text || isStreaming) {
      return;
    }
    setDraft("");
    void sendMessage(text);
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    submit();
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      submit();
    }
  }

  return (
    <div className="flex h-[calc(100vh-3.5rem)] flex-col">
      <div className="flex-1 overflow-y-auto">
        {!messages || messages.length === 0 ? (
          <WelcomeScreen firstName={firstName} isStreaming={isStreaming} sendMessage={sendMessage} />
        ) : (
          <div className="mx-auto flex w-full max-w-3xl flex-col gap-3 px-6 py-8">
            {messages.map((message) => (
              <MessageItem
                key={message.id}
                message={message}
                isStreaming={isStreaming}
              />
            ))}
            <div ref={bottomRef} />
          </div>
        )}
      </div>

      <div className="mx-auto w-full max-w-3xl px-6 pt-2 pb-4">
        <form
          onSubmit={handleSubmit}
          className="flex items-end gap-2 rounded-3xl border border-emerald-200 bg-white p-2 shadow-lg shadow-emerald-900/10"
        >
          <textarea
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={handleKeyDown}
            rows={1}
            placeholder="Pose ta question sur la vie universitaire"
            className="max-h-40 min-h-10 flex-1 resize-none bg-transparent px-3 py-2 outline-none"
          />
          <button
            type="submit"
            disabled={!draft.trim() || isStreaming}
            aria-label="Envoyer"
            className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-emsi text-white transition hover:bg-emsi-dark disabled:bg-gray-300"
          >
            <ArrowUp size={18} />
          </button>
        </form>
        <p className="mt-2 text-center text-xs text-gray-400">{DISCLAIMER}</p>
      </div>
    </div>
  );
}
