import { forwardBackend } from "@/lib/api";

interface Context {
  params: Promise<{ id: string; messageId: string }>;
}

export async function PATCH(request: Request, { params }: Context) {
  const { id, messageId } = await params;
  return forwardBackend(
    `/conversations/${encodeURIComponent(id)}/messages/${encodeURIComponent(messageId)}`,
    request,
  );
}
