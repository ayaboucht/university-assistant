import { redirect } from "next/navigation";

import { AppShell } from "@/components/app-shell";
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
  if (session.mustChangePassword) {
    redirect("/change-password");
  }

  return (
    <ChatProvider>
      <AppShell session={session} sidebar={<Sidebar session={session} />}>
        {children}
      </AppShell>
    </ChatProvider>
  );
}
