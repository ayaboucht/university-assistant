import { forwardBackend } from "@/lib/api";

export function GET(request: Request) {
  const search = new URL(request.url).search;
  return forwardBackend(`/documents/page${search}`, request);
}
