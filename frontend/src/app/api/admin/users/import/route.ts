import { forwardBackend } from "@/lib/api";

export function POST(request: Request) {
  return forwardBackend("/admin/users/import", request);
}
