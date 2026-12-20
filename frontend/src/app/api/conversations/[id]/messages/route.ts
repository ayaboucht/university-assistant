import { forwardBackend } from "@/lib/api";

interface Context {
  params: Promise<{ id: string }>;
}

export async function POST(request: Request, { params }: Context) {
  const { id } = await params;
  return forwardBackend(
    `/conversations/${encodeURIComponent(id)}/messages`,
    request,
  );
}
