import { ChatView } from "@/components/chat/chat-view";
import { displayName } from "@/lib/auth-shared";
import { getSession } from "@/lib/session";

export default async function ChatPage() {
  const session = await getSession();
  const firstName =
    session?.firstName ?? (displayName(session?.email ?? "").split(" ")[0] ?? "");

  return <ChatView firstName={firstName} />;
}
