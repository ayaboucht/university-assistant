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
  const lastMessageId = messages?.at(-1)?.id;
  const showWelcome = !messages?.length;

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ block: "end" });
  }, [activeConversation?.id, lastMessageId]);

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
    <div className="flex h-[calc(100dvh-3.5rem)] flex-col">
      {chat.error && (
        <div role="alert" className="mx-auto my-2 flex w-full max-w-3xl shrink-0 items-center gap-3 rounded-xl bg-red-50 px-4 py-3 text-sm text-red-800">
          <span>{chat.error}</span>
          <button type="button" onClick={chat.reloadHistory} disabled={isBusy} className="font-semibold underline">
            Actualiser l’historique
          </button>
        </div>
      )}
      <div
        data-scroll-region={showWelcome ? undefined : "messages"}
        className={`min-h-0 flex-1 ${showWelcome ? "chat-welcome-viewport overflow-hidden" : "overflow-y-auto"}`}
      >
        {showWelcome ? (
          <WelcomeScreen firstName={firstName} isBusy={isBusy} sendMessage={sendMessage} />
        ) : (
          <div className="mx-auto flex w-full max-w-3xl flex-col gap-3 px-6 py-8">
            {messages.map((message, index) => (
              <MessageItem
                key={message.id}
                message={message}
                isStreaming={isStreaming}
                isBusy={isBusy}
                onEdit={message.role === "user" && messages[index + 1]?.role === "assistant"
                  ? (content) => chat.editMessage(message.id, content)
                  : undefined}
              />
            ))}
            <div ref={bottomRef} />
          </div>
        )}
      </div>

      <div className="mx-auto w-full max-w-3xl shrink-0 px-4 pt-2 pb-[25px] sm:px-6">
        <form
          onSubmit={handleSubmit}
          data-surface="panel"
          className="flex items-end gap-2 rounded-3xl border border-emerald-200 bg-white p-2"
        >
          <textarea
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={handleKeyDown}
            rows={1}
            placeholder="Écris ta question…"
            className="max-h-40 min-h-10 flex-1 resize-none bg-transparent px-3 py-2 outline-none"
          />
          <button
            type="submit"
            data-surface="primary"
            disabled={!draft.trim() || isBusy}
            aria-label="Envoyer"
            className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-emsi text-white transition hover:bg-emsi-dark disabled:bg-gray-300"
          >
            <ArrowUp size={18} />
          </button>
        </form>
      </div>
    </div>
  );
}
