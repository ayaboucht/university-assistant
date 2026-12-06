import { forwardBackend } from "@/lib/api";

type Context = RouteContext<"/api/conversations/[id]">;

export async function GET(request: Request, { params }: Context) {
  const { id } = await params;
  return forwardBackend(`/conversations/${encodeURIComponent(id)}`, request);
}

export async function PATCH(request: Request, { params }: Context) {
  const { id } = await params;
  return forwardBackend(`/conversations/${encodeURIComponent(id)}`, request);
}

export async function DELETE(request: Request, { params }: Context) {
  const { id } = await params;
  return forwardBackend(`/conversations/${encodeURIComponent(id)}`, request);
}
