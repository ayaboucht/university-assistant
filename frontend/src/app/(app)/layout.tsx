import { redirect } from "next/navigation";

import { AppShell } from "@/components/app-shell";
import { ChatProvider } from "@/components/chat/chat-provider";
import { Sidebar } from "@/components/sidebar";
import { mockBackendEnabled } from "@/lib/backend-config";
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
    <ChatProvider mockMode={mockBackendEnabled()}>
      <AppShell session={session} sidebar={<Sidebar session={session} />}>
        {children}
      </AppShell>
    </ChatProvider>
  );
}
