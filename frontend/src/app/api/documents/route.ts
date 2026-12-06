import { forwardBackend } from "@/lib/api";

export function GET(request: Request) {
  return forwardBackend("/documents", request);
}

export function POST(request: Request) {
  return forwardBackend("/documents", request);
}
