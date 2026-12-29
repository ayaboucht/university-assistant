import { forwardBackend } from "@/lib/api";

export function GET(request: Request) {
  return forwardBackend("/admin/users/access-requests", request);
}

export function DELETE(request: Request) {
  const { search } = new URL(request.url);
  return forwardBackend(`/admin/users/access-requests${search}`, request);
}
