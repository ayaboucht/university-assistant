"use client";

import { ArrowUp } from "lucide-react";
import {
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type KeyboardEvent,
} from "react";

import { useChat } from "@/components/chat/chat-provider";
import { MessageItem } from "@/components/chat/message-item";
import { WelcomeScreen } from "@/components/chat/welcome-screen";

export function ChatView({ firstName }: { firstName: string }) {
  const chat = useChat();
  const { activeConversation, isBusy, isStreaming, sendMessage } = chat;
  const [draft, setDraft] = useState("");
  const bottomRef = useRef<HTMLDivElement>(null);
  const messages = activeConversation?.messages;

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ block: "end" });
  }, [messages]);

  function submit() {
    const text = draft.trim();
    if (!text || isBusy) {
      return;
    }
    setDraft("");
    void sendMessage(text).then((sent) => {
      if (!sent) {
        setDraft((current) => current || text);
      }
    });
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
      {chat.error && (
        <div role="alert" className="mx-auto my-2 flex w-full max-w-3xl items-center gap-3 rounded-xl bg-red-50 px-4 py-3 text-sm text-red-800">
          <span>{chat.error}</span>
          <button type="button" onClick={chat.reloadHistory} disabled={isBusy} className="font-semibold underline">
            Actualiser l’historique
          </button>
        </div>
      )}
      <div className="flex-1 overflow-y-auto">
        {!messages || messages.length === 0 ? (
          <WelcomeScreen firstName={firstName} isBusy={isBusy} sendMessage={sendMessage} />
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
            disabled={!draft.trim() || isBusy}
            aria-label="Envoyer"
            className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-emsi text-white transition hover:bg-emsi-dark disabled:bg-gray-300"
          >
            <ArrowUp size={18} />
          </button>
        </form>
        <p className="mt-2 text-center text-xs text-muted">
          Les réponses sont simulées en attendant la connexion aux documents officiels.
        </p>
      </div>
    </div>
  );
}
