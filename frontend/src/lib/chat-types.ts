export interface Source {
  document: string;
  page: number;
  excerpt: string;
}

export type MessageRole = "user" | "assistant";

export interface ChatMessage {
  id: string;
  role: MessageRole;
  content: string;
  sources: Source[];
}

export interface Conversation {
  id: string;
  title: string;
  messages: ChatMessage[];
}
