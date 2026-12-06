import type { components } from "@/lib/api-schema";

export type Source = components["schemas"]["MessageSource"];
export type MessageRole = components["schemas"]["MessageRole"];

export interface ChatMessage {
  id: string;
  role: MessageRole;
  content: string;
  sources: Source[];
  editable?: boolean;
}

export interface ConversationSummary {
  id: string;
  title: string;
}

export interface Conversation extends ConversationSummary {
  messages: ChatMessage[];
}
