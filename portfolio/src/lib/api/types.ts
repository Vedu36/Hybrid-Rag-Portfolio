/**
 * Contracts mirroring the FastAPI service in `backend/`.
 * Keep these snake-free: the service emits camelCase JSON.
 */

export type AiProvider = "ollama" | "openai" | "groq";

export type RagSourceType = "resume" | "github";
export type RagRetrievalMode = "hybrid" | "lexical";
export type RagRerankMode = "llm" | "rrf";
export type IngestionStatus =
  | "running"
  | "succeeded"
  | "partial"
  | "failed";

export interface BackendStatus {
  configured: boolean;
  provider: AiProvider;
  model: string;
  host: string;
  isLocal: boolean;
  keyConfigured: boolean;
  contentLoaded: boolean;
  retrievalLimit: number;
  memoryConversations: number;
  cacheEntries: number;
}

export interface AiStatus {
  configured: boolean;
  reachable: boolean;
  provider: AiProvider | "unavailable" | "unknown";
  model: string;
  host: string;
  backendHost: string;
  isLocal: boolean;
  keyConfigured: boolean;
  contentLoaded: boolean;
  retrievalLimit?: number;
  memoryConversations?: number;
  cacheEntries?: number;
}

export interface AiProbeResult {
  ok: boolean;
  latencyMs: number;
  provider: string;
  model: string;
  modelAvailable: boolean | null;
  host: string;
  error?: string | null;
}

export interface ContentSummary {
  loaded: boolean;
  source: string;
  version: number;
  projects: number;
  chunks: number;
  experience: number;
  skillGroups: number;
}

export interface BackendHealth {
  ok: boolean;
  service: string;
  environment: string;
  content: ContentSummary;
  provider: {
    configured: boolean;
    provider: AiProvider;
    model: string;
    host: string;
    isLocal: boolean;
    keyConfigured: boolean;
    contentLoaded: boolean;
  };
  timestamp: string;
}

export interface BackendHealthResult {
  reachable: boolean;
  ok: boolean;
  latencyMs: number;
  data?: BackendHealth;
  error?: string;
}

export interface RetrievalEvalCase {
  question: string;
  expected: string;
  ranked: string[];
  rank: number | null;
  passed: boolean;
}

export interface RetrievalEvalReport {
  limit: number;
  cases: RetrievalEvalCase[];
  hitAt1: number;
  hitAtK: number;
  mrr: number;
}

export type OpsEventValue = string | number | boolean;

export interface OpsTraceEvent {
  id: string;
  traceId: string;
  seq: number;
  kind: string;
  name: string;
  status: string;
  at: string;
  durationMs: number | null;
  attributes: Record<string, OpsEventValue>;
}

export interface OpsTraceSummary {
  id: string;
  method: string;
  path: string;
  startedAt: string;
  finishedAt: string | null;
  statusCode: number | null;
  durationMs: number | null;
  error: string | null;
  eventCount: number;
  eventKinds: Record<string, number>;
}

export interface OpsTrace extends OpsTraceSummary {
  events: OpsTraceEvent[];
}

export interface OpsError {
  traceId: string;
  kind: string;
  name: string;
  at: string;
  reason: OpsEventValue | null;
}

export interface OpsSummary {
  generatedAt: string;
  startedAt: string;
  capacity: number;
  storedTraces: number;
  droppedEvents: number;
  eventsByKind: Record<string, number>;
  eventsByStatus: Record<string, number>;
  latencyMs: {
    p50: number | null;
    p95: number | null;
    max: number | null;
    sampleSize: number;
  };
  recentErrors: OpsError[];
  langfuse: {
    enabled: boolean;
    exported?: number;
    dropped?: number;
  };
}

export interface OpsHistory {
  summary: OpsSummary;
  traces: OpsTraceSummary[];
  count: number;
  capacity: number;
}

export type OpsStreamEvent =
  | ({ type: "summary" } & OpsSummary)
  | ({ type: "trace-event" } & OpsTraceEvent)
  | { type: "trace-end"; trace: OpsTraceSummary };

export type FeedbackReason = "inaccurate" | "slow" | "unhelpful" | "other";

export interface FeedbackPayload {
  rating: number;
  reason?: FeedbackReason;
  comment?: string;
  traceId?: string;
  conversationId?: string;
}

export interface FeedbackRecent {
  id: string;
  createdAt: string;
  rating: number;
  helpful: boolean;
  reason: string | null;
  comment: string | null;
  traceId: string | null;
}

export interface FeedbackSummary {
  total: number;
  averageRating: number | null;
  helpfulRate: number | null;
  commentCount: number;
  byReason: Record<string, number>;
  byPromptVersion: Record<string, number>;
  recent: FeedbackRecent[];
}

export interface ChatMessagePayload {
  role: "user" | "assistant";
  content: string;
}

export interface RagCitation {
  index: number;
  chunkId: string;
  title: string;
  documentTitle: string;
  sourceType: RagSourceType;
  sourceLabel: string;
  uri: string | null;
  snippet: string;
}

export interface RagSearchHit {
  chunkId: string;
  documentId: string;
  documentExternalId: string;
  title: string;
  documentTitle: string;
  sourceType: RagSourceType;
  sourceLabel: string;
  uri: string | null;
  kind: string;
  content: string;
  metadata: Record<string, string>;
  denseScore: number | null;
  bm25Score: number | null;
  rrfScore: number;
  rerankScore: number | null;
}

export interface RagFilters {
  sourceTypes?: RagSourceType[];
  kinds?: string[];
  metadata?: Record<string, string>;
}

export interface RagSearchResponse {
  query: string;
  rewrittenQuery: string;
  retrievalMode: RagRetrievalMode;
  rerankMode: RagRerankMode;
  hits: RagSearchHit[];
  citations: RagCitation[];
  abstained: boolean;
  latencyMs: number;
}

export interface RagRunSummary {
  runId: string;
  sourceType: RagSourceType;
  status: IngestionStatus;
  startedAt: string;
  finishedAt: string | null;
  documentsSeen: number;
  documentsIndexed: number;
  documentsSkipped: number;
  chunksIndexed: number;
  errors: string[];
}

export interface RagSourceStatus {
  sourceType: RagSourceType;
  externalId: string;
  label: string;
  uri: string | null;
  documents: number;
  chunks: number;
  lastIngestedAt: string | null;
}

export interface RagStatus {
  configured: boolean;
  reachable: boolean;
  databaseHost: string | null;
  embeddingProvider: string;
  embeddingModel: string;
  embeddingDimensions: number;
  sources: RagSourceStatus[];
  documents: number;
  chunks: number;
  lastRuns: RagRunSummary[];
  error?: string | null;
}

export interface RagIngestRunRef {
  runId: string;
  sourceType: RagSourceType;
  status: IngestionStatus;
}

export interface RagIngestResponse {
  accepted: boolean;
  runs: RagIngestRunRef[];
}

export interface RagReconcileRunRef {
  runId: string;
  sourceType: RagSourceType;
  status: IngestionStatus;
}

export interface RagReconcileResponse {
  accepted: boolean;
  reason?: string;
  runs?: RagReconcileRunRef[];
}

export interface RagEvalCaseResult {
  question: string;
  expectedChunkIds: string[];
  retrievedChunkIds: string[];
  recallAtK: number;
  reciprocalRank: number;
  citationAccuracy: number | null;
  faithfulness: number | null;
  error?: string | null;
}

export interface RagEvalReport {
  dataset: string;
  datasetVersion?: string;
  k: number;
  cases: RagEvalCaseResult[];
  recallAtK: number;
  mrr: number;
  citationAccuracy: number | null;
  faithfulness: number | null;
  faithfulnessMethod: string;
  judgedCases: number;
  thresholds?: Record<string, number>;
  passed?: boolean | null;
  failedChecks?: string[];
  uncheckedChecks?: string[];
}

export interface GatewayRouterSnapshot {
  routable: boolean;
  fastModel: string;
  strongModel: string;
  helperModel: string;
  configuredModel: string;
  threshold: number;
}

export type GatewayCircuitState = "closed" | "open" | "half_open";

export interface GatewayCircuitSnapshot {
  name: string;
  state: GatewayCircuitState;
  failures: number;
  failureThreshold: number;
  cooldownSeconds: number;
  retryInSeconds: number;
}

export interface GatewayCacheSnapshot {
  backend: string | null;
  prefix?: string;
  hits: Record<string, number>;
  misses: Record<string, number>;
  hitRate: Record<string, number>;
  overallHitRate: number;
  sets: number;
  errors: number;
  invalidations: number;
  invalidatedKeys: number;
  stampedeWaits: number;
  lastInvalidationMs: number | null;
  lastInvalidatedAt: string | null;
  lastError: string | null;
}

export interface GatewayUsageSnapshot {
  calls: number;
  promptTokens: number;
  completionTokens: number;
  totalTokens: number;
  retries: number;
  fallbacks: number;
  cacheHits: Record<string, number>;
  avoidedPromptTokens: number;
  avoidedCompletionTokens: number;
  avoidedTotalTokens: number;
  byModel: Record<string, number>;
  byTask: Record<string, number>;
  day: string;
  dayTokens: number;
  dailyTokenBudget: number;
  budgetRemaining: number | null;
  startedAt: string;
  estimatedCostUsd: number | null;
  estimatedSavingsUsd: number | null;
  priceConfigured: boolean;
}

export interface GatewayStatus {
  provider: AiProvider;
  model: string;
  groqConfigured: boolean;
  cacheBackend: string;
  cacheConfigured: boolean;
  router: GatewayRouterSnapshot;
  circuits: GatewayCircuitSnapshot[];
  usage: GatewayUsageSnapshot;
  webhookConfigured: boolean;
  reconcileIntervalSeconds: number;
  rag?: {
    versions: Record<string, unknown>;
    embeddings: Record<string, unknown>;
    cache?: GatewayCacheSnapshot;
  };
}

export type ChatEvent =
  | {
      type: "meta";
      retrieved: string[];
      provider: AiProvider;
      model: string;
      cacheTier?: string | null;
      promptTokens?: number;
      completionTokens?: number;
      generationLatencyMs?: number;
      conversationId: string | null;
      contentSource: string;
      retrievalMode?: RagRetrievalMode;
      rerankMode?: RagRerankMode;
    }
  | { type: "delta"; text: string }
  | { type: "citations"; citations: RagCitation[] }
  | { type: "abstained"; reason: string }
  | { type: "done" }
  | { type: "error"; message: string };
