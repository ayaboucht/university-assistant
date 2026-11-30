import { FileText, GraduationCap, User } from "lucide-react";

import type { ChatMessage, Source } from "@/lib/chat-types";

interface MessageItemProps {
  message: ChatMessage;
  isStreaming: boolean;
}

function SourcesPanel({ sources }: { sources: Source[] }) {
  return (
    <details className="mt-3 rounded-xl border border-emerald-100 bg-gray-50 px-3 py-2 text-sm">
      <summary className="flex cursor-pointer items-center gap-2 font-semibold text-emsi">
        <FileText size={16} />
        Sources ({sources.length})
      </summary>
      <ul className="mt-2 space-y-2">
        {sources.map((source) => (
          <li key={`${source.document}-${source.page}`}>
            <p className="font-semibold">
              {source.document}, page {source.page}
            </p>
            <p className="text-muted">{source.excerpt}</p>
          </li>
        ))}
      </ul>
    </details>
  );
}

export function MessageItem({ message, isStreaming }: MessageItemProps) {
  const isUser = message.role === "user";
  const isThinking = !isUser && isStreaming && message.content === "";

  return (
    <div
      className={`flex items-start gap-3 rounded-2xl border p-4 shadow-sm ${
        isUser ? "border-emerald-200 bg-emsi-light" : "border-emerald-100 bg-white"
      }`}
    >
      <span
        className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg text-white ${
          isUser ? "bg-emsi" : "bg-emsi-dark"
        }`}
      >
        {isUser ? <User size={18} /> : <GraduationCap size={18} />}
      </span>
      <div className="min-w-0 flex-1">
        {isThinking ? (
          <p className="text-sm text-muted">Recherche dans les documents…</p>
        ) : (
          <p className="leading-relaxed whitespace-pre-wrap">
            {message.content}
          </p>
        )}
        {message.sources.length > 0 && <SourcesPanel sources={message.sources} />}
      </div>
    </div>
  );
}
