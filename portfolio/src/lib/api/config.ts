import type { AiStatus } from "@/lib/api/types";

/**
 * Server-only backend address. This module deliberately avoids `server-only`
 * so the pure helpers can be unit-tested; do not import it from a client
 * component. Browser code talks to `/api/*` on the Next.js origin instead.
 */
export const DEFAULT_AI_BACKEND_URL = "http://127.0.0.1:8000";

export function getAiBackendUrl(): string {
  return (process.env.AI_BACKEND_URL?.trim() || DEFAULT_AI_BACKEND_URL).replace(
    /\/+$/,
    "",
  );
}

export function getAiBackendToken(): string | null {
  return process.env.AI_BACKEND_TOKEN?.trim() || null;
}

export function unavailableStatus(): AiStatus {
  return {
    configured: false,
    reachable: false,
    provider: "unavailable",
    model: "not connected",
    host: "unavailable",
    backendHost: getAiBackendUrl(),
    isLocal: false,
    keyConfigured: false,
    contentLoaded: false,
  };
}

export function aiBackendUnavailableMessage(): string {
  return `Could not reach the AI backend at ${getAiBackendUrl()}. Start it with "cd backend && uv run uvicorn portfolio_ai.main:app --port 8000", or set AI_BACKEND_URL.`;
}
