import { displayName } from "@/lib/auth-shared";
import { getSession } from "@/lib/session";

export default async function ChatPage() {
  const session = await getSession();
  const firstName = displayName(session?.email ?? "").split(" ")[0];

  return (
    <div className="mx-auto max-w-3xl pt-12 text-center">
      <h1 className="text-3xl font-bold text-emsi">
        Bonjour {firstName}, comment puis-je t’aider ?
      </h1>
      <p className="mt-2 text-muted">Le chat arrive à l’étape suivante.</p>
    </div>
  );
}