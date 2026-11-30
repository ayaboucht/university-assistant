import { redirect } from "next/navigation";

import { ChatProvider } from "@/components/chat/chat-provider";
import { Sidebar } from "@/components/sidebar";
import { getSession } from "@/lib/session";

export default async function AppLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const session = await getSession();
  if (!session) {
    redirect("/login");
  }

  return (
    <ChatProvider>
      <div className="flex min-h-screen">
        <Sidebar session={session} />
        <main className="min-w-0 flex-1">{children}</main>
      </div>
    </ChatProvider>
  );
}
