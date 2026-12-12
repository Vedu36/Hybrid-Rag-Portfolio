import "server-only";

import {
  aiBackendUnavailableMessage,
  getAiBackendToken,
  getAiBackendUrl,
  unavailableStatus,
} from "@/lib/api/config";
import type {
  AiProbeResult,
  AiStatus,
  BackendHealth,
  BackendHealthResult,
  BackendStatus,
  ChatMessagePayload,
  ContentSummary,
  FeedbackPayload,
  FeedbackSummary,
  GatewayStatus,
  OpsHistory,
  OpsSummary,
  OpsTrace,
  OpsTraceSummary,
  RagEvalReport,
  RagIngestResponse,
  RagReconcileResponse,
  RagSourceType,
  RagStatus,
  RetrievalEvalReport,
} from "@/lib/api/types";

function authHeaders(): Headers {
  const headers = new Headers();
  const token = getAiBackendToken();
  if (token) headers.set("X-Service-Token", token);
  return headers;
}

function backendUrl(path: string): string {
  return `${getAiBackendUrl()}${path}`;
}

async function readErrorDetail(response: Response): Promise<string> {
  try {
    const text = await response.text();
    if (!text) return "";
    try {
      const parsed = JSON.parse(text) as { detail?: unknown; error?: unknown };
      if (typeof parsed.detail === "string") return parsed.detail.slice(0, 300);
      if (typeof parsed.error === "string") return parsed.error.slice(0, 300);
    } catch {
      // Fall through to plain text.
    }
    return text.replace(/\s+/g, " ").slice(0, 300);
  } catch {
    return "";
  }
}

async function request(
  path: string,
  init: RequestInit,
  timeoutMs: number,
): Promise<Response> {
  const headers = authHeaders();
  new Headers(init.headers).forEach((value, key) => headers.set(key, value));
  headers.set("Cache-Control", "no-store");

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await fetch(backendUrl(path), {
      ...init,
      headers,
      cache: "no-store",
      signal: controller.signal,
    });
  } finally {
    clearTimeout(timer);
  }
}

export async function getBackendStatus(): Promise<AiStatus> {
  try {
    const response = await request("/v1/status", { method: "GET" }, 2_500);
    if (!response.ok) return unavailableStatus();

    const data = (await response.json()) as BackendStatus;
    return {
      configured: data.configured,
      reachable: true,
      provider: data.provider,
      model: data.model,
      host: data.host,
      backendHost: getAiBackendUrl(),
      isLocal: data.isLocal,
      keyConfigured: data.keyConfigured,
      contentLoaded: data.contentLoaded,
      retrievalLimit: data.retrievalLimit,
      memoryConversations: data.memoryConversations,
      cacheEntries: data.cacheEntries,
    };
  } catch {
    return unavailableStatus();
  }
}

export async function getBackendHealth(): Promise<BackendHealthResult> {
  const started = performance.now();
  try {
    const response = await request("/v1/health", { method: "GET" }, 3_000);
    const latencyMs = Math.round(performance.now() - started);

    if (!response.ok) {
      return {
        reachable: true,
        ok: false,
        latencyMs,
        error: `AI backend returned HTTP ${response.status}.`,
      };
    }

    const data = (await response.json()) as BackendHealth;
    return { reachable: true, ok: data.ok !== false, latencyMs, data };
  } catch {
    return {
      reachable: false,
      ok: false,
      latencyMs: Math.round(performance.now() - started),
      error: aiBackendUnavailableMessage(),
    };
  }
}

export async function probeBackendAi(): Promise<AiProbeResult> {
  const started = performance.now();
  const fallback = (error: string): AiProbeResult => ({
    ok: false,
    latencyMs: Math.round(performance.now() - started),
    provider: "unavailable",
    model: "not connected",
    modelAvailable: null,
    host: "unavailable",
    error,
  });

  try {
    const response = await request(
      "/v1/diagnostics",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: "ai" }),
      },
      15_000,
    );

    if (!response.ok) {
      const detail = await readErrorDetail(response);
      return fallback(
        `AI backend returned HTTP ${response.status}${detail ? `: ${detail}` : ""}`,
      );
    }

    const body = (await response.json()) as { ai?: AiProbeResult };
    return body.ai ?? fallback("The AI backend returned no probe result.");
  } catch {
    return fallback(aiBackendUnavailableMessage());
  }
}

export async function reloadBackendContent(): Promise<{
  ok: boolean;
  content?: ContentSummary;
  error?: string;
}> {
  try {
    const response = await request(
      "/v1/content/ingest",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ source: "file" }),
      },
      12_000,
    );

    if (!response.ok) {
      const detail = await readErrorDetail(response);
      return {
        ok: false,
        error: `AI backend returned HTTP ${response.status}${detail ? `: ${detail}` : ""}`,
      };
    }

    const body = (await response.json()) as { summary: ContentSummary };
    return { ok: true, content: body.summary };
  } catch {
    return { ok: false, error: aiBackendUnavailableMessage() };
  }
}

export async function runRetrievalEvals(): Promise<RetrievalEvalReport | null> {
  try {
    const response = await request("/v1/evals/retrieval", { method: "GET" }, 10_000);
    if (!response.ok) return null;
    return (await response.json()) as RetrievalEvalReport;
  } catch {
    return null;
  }
}

export async function getRagStatus(): Promise<RagStatus | null> {
  try {
    const response = await request("/v1/rag/status", { method: "GET" }, 2_500);
    if (!response.ok) return null;
    return (await response.json()) as RagStatus;
  } catch {
    return null;
  }
}

export async function getGatewayStatus(): Promise<GatewayStatus | null> {
  try {
    const response = await request("/v1/gateway/status", { method: "GET" }, 2_500);
    if (!response.ok) return null;
    return (await response.json()) as GatewayStatus;
  } catch {
    return null;
  }
}

export async function startRagIngestion(
  sources: RagSourceType[],
  options: { force?: boolean } = {},
): Promise<{ ok: boolean; result?: RagIngestResponse; error?: string }> {
  try {
    const response = await request(
      "/v1/rag/ingest",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ sources, force: options.force ?? false }),
      },
      15_000,
    );

    if (!response.ok) {
      const detail = await readErrorDetail(response);
      return {
        ok: false,
        error: `AI backend returned HTTP ${response.status}${detail ? `: ${detail}` : ""}`,
      };
    }

    return { ok: true, result: (await response.json()) as RagIngestResponse };
  } catch {
    return { ok: false, error: aiBackendUnavailableMessage() };
  }
}

export async function reconcileRag(): Promise<{
  ok: boolean;
  result?: RagReconcileResponse;
  error?: string;
}> {
  try {
    const response = await request("/v1/rag/reconcile", { method: "POST" }, 15_000);
    if (!response.ok) {
      const detail = await readErrorDetail(response);
      return {
        ok: false,
        error: `AI backend returned HTTP ${response.status}${detail ? `: ${detail}` : ""}`,
      };
    }
    return { ok: true, result: (await response.json()) as RagReconcileResponse };
  } catch {
    return { ok: false, error: aiBackendUnavailableMessage() };
  }
}

export async function getRagEvals(  options: { k?: number; judge?: boolean } = {},
): Promise<RagEvalReport | null> {
  const params = new URLSearchParams({
    k: String(options.k ?? 5),
    judge: String(options.judge ?? false),
    generate: "false",
  });
  try {
    const response = await request(
      `/v1/rag/evals?${params.toString()}`,
      { method: "GET" },
      20_000,
    );
    if (!response.ok) return null;
    return (await response.json()) as RagEvalReport;
  } catch {
    return null;
  }
}

export function backendChatResponse(
  payload: { conversationId?: string; messages: ChatMessagePayload[] },
  signal: AbortSignal,
): Promise<Response> {
  const headers = authHeaders();
  headers.set("Content-Type", "application/json");

  return fetch(backendUrl("/v1/chat"), {
    method: "POST",
    headers,
    body: JSON.stringify(payload),
    cache: "no-store",
    signal,
  });
}

export async function getOpsHistory(): Promise<OpsHistory | null> {
  try {
    const [summaryResponse, tracesResponse] = await Promise.all([
      request("/v1/ops/summary", { method: "GET" }, 2_500),
      request("/v1/ops/traces?limit=50", { method: "GET" }, 2_500),
    ]);
    if (!summaryResponse.ok || !tracesResponse.ok) return null;

    const summary = (await summaryResponse.json()) as OpsSummary;
    const traces = (await tracesResponse.json()) as {
      traces: OpsTraceSummary[];
      capacity: number;
      count: number;
    };
    return {
      summary,
      traces: traces.traces,
      count: traces.count,
      capacity: traces.capacity,
    };
  } catch {
    return null;
  }
}

export async function getOpsTrace(
  traceId: string,
): Promise<OpsTrace | null> {
  try {
    const response = await request(
      `/v1/ops/traces/${encodeURIComponent(traceId)}`,
      { method: "GET" },
      2_500,
    );
    if (!response.ok) return null;
    return (await response.json()) as OpsTrace;
  } catch {
    return null;
  }
}

export function backendOpsStream(signal: AbortSignal): Promise<Response> {
  return fetch(backendUrl("/v1/ops/stream"), {
    method: "GET",
    headers: authHeaders(),
    cache: "no-store",
    signal,
  });
}

export async function getFeedbackSummary(): Promise<FeedbackSummary | null> {
  try {
    const response = await request(
      "/v1/feedback/summary",
      { method: "GET" },
      2_500,
    );
    if (!response.ok) return null;
    return (await response.json()) as FeedbackSummary;
  } catch {
    return null;
  }
}

export async function submitFeedback(
  payload: FeedbackPayload,
): Promise<{ ok: boolean; error?: string }> {
  try {
    const response = await request(
      "/v1/feedback",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      },
      5_000,
    );
    if (!response.ok) {
      const detail = await readErrorDetail(response);
      return {
        ok: false,
        error: `Feedback could not be saved${detail ? `: ${detail}` : "."}`,
      };
    }
    return { ok: true };
  } catch {
    return { ok: false, error: aiBackendUnavailableMessage() };
  }
}

export { aiBackendUnavailableMessage, readErrorDetail };
