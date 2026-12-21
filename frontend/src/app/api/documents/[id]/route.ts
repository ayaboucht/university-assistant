import { forwardBackend } from "@/lib/api";

export async function PATCH(
  request: Request,
  { params }: RouteContext<"/api/documents/[id]">,
) {
  const { id } = await params;
  return forwardBackend(`/documents/${encodeURIComponent(id)}`, request);
}

export async function DELETE(
  request: Request,
  { params }: RouteContext<"/api/documents/[id]">,
) {
  const { id } = await params;
  return forwardBackend(`/documents/${encodeURIComponent(id)}`, request);
}
