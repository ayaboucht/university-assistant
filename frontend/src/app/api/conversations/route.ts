import { forwardBackend } from "@/lib/api";

export function GET(request: Request) {
  return forwardBackend("/conversations", request);
}

export function POST(request: Request) {
  return forwardBackend("/conversations", request);
}
