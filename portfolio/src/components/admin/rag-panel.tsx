"use client";

import {
  CheckCircle2,
  Database,
  Gauge,
  Loader2,
  RefreshCw,
  ShieldCheck,
  TriangleAlert,
} from "lucide-react";
import { useState } from "react";
import type {
  GatewayStatus,
  IngestionStatus,
  RagEvalReport,
  RagReconcileResponse,
  RagSourceType,
  RagStatus,
} from "@/lib/api/types";

type Pending =
  | "status"
  | "resume"
  | "github"
  | "all"
  | "evals"
  | "reconcile"
  | null;

interface RagDiagnosticResponse {
  status?: RagStatus | null;
  gateway?: GatewayStatus | null;
  ingest?: { accepted: boolean; runs: { sourceType: string; status: string }[] };
  evals?: RagEvalReport;
  reconcile?: RagReconcileResponse;
  error?: string;
}

const STATUS_TONE: Record<IngestionStatus, string> = {
  running: "text-electric",
  succeeded: "text-signal",
  partial: "text-amber-300",
  failed: "text-ember",
};

function summary(status: RagStatus): string {
  if (!status.configured) return "Not configured";
  if (!status.reachable) return "Unreachable";
  return `${status.documents} documents · ${status.chunks} chunks`;
}

export function RagPanel({ initialStatus }: { initialStatus: RagStatus | null }) {
  const [status, setStatus] = useState<RagStatus | null>(initialStatus);
  const [gateway, setGateway] = useState<GatewayStatus | null>(null);
  const [evals, setEvals] = useState<RagEvalReport | null>(null);
  const [pending, setPending] = useState<Pending>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const post = async (
    action: "ingest" | "evals" | "reconcile",
    body: {
      sources?: RagSourceType[];
      force?: boolean;
      k?: number;
      judge?: boolean;
    },
    pendingKey: Pending,
  ) => {
    setPending(pendingKey);
    setError(null);
    setMessage(null);

    try {
      const response = await fetch("/api/admin/rag", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action, ...body }),
      });
      const data = (await response.json()) as RagDiagnosticResponse;
      if (!response.ok) {
        throw new Error(data.error ?? "The RAG request failed.");
      }

      if (data.ingest) {
        setMessage(
          `Ingestion accepted for ${data.ingest.runs
            .map((run) => run.sourceType)
            .join(", ")}. Refresh status to see progress.`,
        );
      }
      if (data.evals) {
        setEvals(data.evals);
        setMessage(
          `Retrieval evaluation ran over ${data.evals.cases.length} cases (k=${data.evals.k}).`,
        );
      }
      if (data.reconcile) {
        setMessage(
          data.reconcile.accepted
            ? "Reconciliation started. Unchanged GitHub documents are skipped by content hash."
            : `Reconciliation did not run: ${data.reconcile.reason ?? "unknown reason"}.`,
        );
      }
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The RAG request failed.");
    } finally {
      setPending(null);
    }
  };

  const refresh = async () => {
    setPending("status");
    setError(null);
    setMessage(null);
    try {
      const response = await fetch("/api/admin/rag");
      const data = (await response.json()) as RagDiagnosticResponse;
      if (!response.ok) throw new Error(data.error ?? "Status refresh failed.");
      setStatus(data.status ?? null);
      setGateway(data.gateway ?? null);
      setMessage("RAG status refreshed.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Status refresh failed.");
    } finally {
      setPending(null);
    }
  };

  return (
    <section className="rounded-xl border border-line bg-ink-card/50">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-5 py-4">
        <div className="flex items-center gap-2">
          <Database className="size-4 text-signal" aria-hidden="true" />
          <h2 className="text-sm font-semibold text-paper">Hybrid RAG</h2>
          <span className="font-mono text-[0.5rem] uppercase tracking-[0.1em] text-muted">
            {status ? summary(status) : "No status"}
          </span>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <ActionButton
            label="Refresh"
            icon={RefreshCw}
            pending={pending === "status"}
            disabled={pending !== null}
            onClick={() => void refresh()}
          />
          <ActionButton
            label="Resume"
            icon={RefreshCw}
            pending={pending === "resume"}
            disabled={pending !== null}
            onClick={() => void post("ingest", { sources: ["resume"] }, "resume")}
          />
          <ActionButton
            label="GitHub"
            icon={RefreshCw}
            pending={pending === "github"}
            disabled={pending !== null}
            onClick={() => void post("ingest", { sources: ["github"] }, "github")}
          />
          <ActionButton
            label="Reconcile"
            icon={ShieldCheck}
            pending={pending === "reconcile"}
            disabled={pending !== null}
            onClick={() => void post("reconcile", {}, "reconcile")}
          />
          <ActionButton
            label="Reindex all"
            icon={Database}
            pending={pending === "all"}
            disabled={pending !== null}
            onClick={() =>
              void post("ingest", { sources: ["resume", "github"] }, "all")
            }
            primary
          />
        </div>
      </div>

      <div className="space-y-4 p-5">
        <dl className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Metric
            label="Database"
            value={
              status?.configured
                ? status.reachable
                  ? "Reachable"
                  : "Unreachable"
                : "Not configured"
            }
            tone={
              status?.configured && status.reachable ? "text-signal" : "text-ember"
            }
          />
          <Metric
            label="Embeddings"
            value={
              status
                ? `${status.embeddingModel} · ${status.embeddingDimensions}d`
                : "—"
            }
          />
          <Metric label="Documents" value={String(status?.documents ?? 0)} />
          <Metric label="Chunks" value={String(status?.chunks ?? 0)} />
        </dl>

        {status?.sources.length ? (
          <div className="overflow-hidden rounded-lg border border-line">
            <table className="w-full text-left">
              <thead className="bg-white/[0.02] font-mono text-[0.5rem] uppercase tracking-[0.1em] text-muted">
                <tr>
                  <th className="px-3 py-2 font-normal">Source</th>
                  <th className="px-3 py-2 font-normal">Documents</th>
                  <th className="px-3 py-2 font-normal">Chunks</th>
                  <th className="px-3 py-2 font-normal">Last ingested</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {status.sources.map((source) => (
                  <tr key={source.externalId} className="text-[0.6875rem]">
                    <td className="px-3 py-2">
                      <p className="text-paper-dim">{source.label}</p>
                      <p className="font-mono text-[0.5rem] text-muted">
                        {source.externalId}
                      </p>
                    </td>
                    <td className="px-3 py-2 text-paper-dim">{source.documents}</td>
                    <td className="px-3 py-2 text-paper-dim">{source.chunks}</td>
                    <td className="px-3 py-2 font-mono text-[0.5625rem] text-muted">
                      {source.lastIngestedAt
                        ? new Date(source.lastIngestedAt).toLocaleString()
                        : "never"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}

        {status?.lastRuns.length ? (
          <div className="space-y-2">
            <p className="font-mono text-[0.5rem] uppercase tracking-[0.14em] text-muted">
              Recent ingestion runs
            </p>
            <ul className="space-y-1.5">
              {status.lastRuns.map((run) => (
                <li
                  key={run.runId}
                  className="rounded-lg border border-line bg-ink px-3 py-2"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-mono text-[0.5625rem] text-paper-dim">
                      {run.sourceType}
                    </span>
                    <span
                      className={`font-mono text-[0.5rem] uppercase tracking-[0.1em] ${STATUS_TONE[run.status]}`}
                    >
                      {run.status}
                    </span>
                  </div>
                  <p className="mt-1 font-mono text-[0.5rem] leading-5 text-muted">
                    seen {run.documentsSeen} · indexed {run.documentsIndexed} ·
                    skipped {run.documentsSkipped} · chunks {run.chunksIndexed}
                  </p>
                  {run.errors.length ? (
                    <p className="mt-1 break-all font-mono text-[0.5rem] leading-5 text-ember/80">
                      {run.errors.slice(0, 2).join(" · ")}
                    </p>
                  ) : null}
                </li>
              ))}
            </ul>
          </div>
        ) : null}

        <div className="rounded-lg border border-line bg-ink p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Gauge className="size-3.5 text-signal/80" aria-hidden="true" />
              <p className="font-mono text-[0.5625rem] uppercase tracking-[0.14em] text-muted">
                Retrieval evaluation
              </p>
            </div>
            <ActionButton
              label="Run (k=5)"
              icon={Gauge}
              pending={pending === "evals"}
              disabled={pending !== null}
              onClick={() => void post("evals", {}, "evals")}
            />
          </div>
          {evals ? (
            <div className="mt-3 grid gap-2 sm:grid-cols-4">
              <Metric label="Recall@K" value={evals.recallAtK.toFixed(3)} />
              <Metric label="MRR" value={evals.mrr.toFixed(3)} />
              <Metric
                label="Citation acc."
                value={
                  evals.citationAccuracy === null
                    ? "not run"
                    : evals.citationAccuracy.toFixed(3)
                }
              />
              <Metric
                label="Faithfulness"
                value={
                  evals.faithfulness === null
                    ? evals.faithfulnessMethod
                    : `${evals.faithfulness.toFixed(3)} · judge`
                }
              />
              <p className="sm:col-span-4 font-mono text-[0.5rem] leading-5 text-muted">
                dataset {evals.dataset}
                {evals.datasetVersion ? ` v${evals.datasetVersion}` : ""} · k={evals.k} · cases{" "}
                {evals.cases.length} · method {evals.faithfulnessMethod}
              </p>
              {evals.passed !== undefined && evals.passed !== null ? (
                <p
                  className={
                    evals.passed
                      ? "sm:col-span-4 font-mono text-[0.5rem] leading-5 text-emerald-300"
                      : "sm:col-span-4 font-mono text-[0.5rem] leading-5 text-rose-300"
                  }
                >
                  {evals.passed ? "thresholds met" : "thresholds failed"}
                  {evals.failedChecks?.length
                    ? ` · failed: ${evals.failedChecks.join(", ")}`
                    : ""}
                  {evals.uncheckedChecks?.length
                    ? ` · not measured: ${evals.uncheckedChecks.join(", ")}`
                    : ""}
                </p>
              ) : null}
            </div>
          ) : (
            <p className="mt-3 text-[0.6875rem] leading-5 text-muted">
              Runs document-level Recall@K and MRR. Faithfulness is only reported
              when a Groq judge is configured; otherwise the method is labeled.
            </p>
          )}
        </div>

        <GatewayCard gateway={gateway} />
      </div>

      <div aria-live="polite">
        {message ? (
          <p className="flex items-center gap-2 border-t border-line px-5 py-3 text-xs text-signal">
            <CheckCircle2 className="size-3.5" aria-hidden="true" />
            {message}
          </p>
        ) : null}
        {error ? (
          <p className="flex items-center gap-2 border-t border-ember/20 bg-ember/[0.05] px-5 py-3 text-xs text-ember">
            <TriangleAlert className="size-3.5" aria-hidden="true" />
            {error}
          </p>
        ) : null}
      </div>
    </section>
  );
}

function GatewayCard({ gateway }: { gateway: GatewayStatus | null }) {
  if (!gateway) {
    return (
      <div className="rounded-lg border border-line bg-ink p-4">
        <div className="flex items-center gap-2">
          <ShieldCheck className="size-3.5 text-signal/80" aria-hidden="true" />
          <p className="font-mono text-[0.5625rem] uppercase tracking-[0.14em] text-muted">
            Gateway &amp; cache
          </p>
        </div>
        <p className="mt-3 text-[0.6875rem] leading-5 text-muted">
          Refresh status to load cache hit rates, model routing, token usage,
          circuit state, and webhook configuration.
        </p>
      </div>
    );
  }

  const usage = gateway.usage;
  const cache = gateway.rag?.cache;
  const tiers = ["answer-exact", "semantic", "retrieval", "completion", "tool"];
  const openCircuits = gateway.circuits.filter((circuit) => circuit.state !== "closed");

  return (
    <div className="space-y-3 rounded-lg border border-line bg-ink p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <ShieldCheck className="size-3.5 text-signal/80" aria-hidden="true" />
          <p className="font-mono text-[0.5625rem] uppercase tracking-[0.14em] text-muted">
            Gateway &amp; cache
          </p>
        </div>
        <span className="font-mono text-[0.5rem] uppercase tracking-[0.1em] text-muted">
          {gateway.provider} · cache {gateway.cacheBackend}
        </span>
      </div>

      <dl className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
        <Metric
          label="Cache hit rate"
          value={
            cache
              ? `${(cache.overallHitRate * 100).toFixed(1)}% overall`
              : "no cache stats"
          }
          tone={
            cache && cache.overallHitRate > 0 ? "text-signal" : "text-paper-dim"
          }
        />
        <Metric
          label="Model routing"
          value={
            gateway.router.routable
              ? `${gateway.router.fastModel} → ${gateway.router.strongModel}`
              : `single model · ${gateway.router.configuredModel}`
          }
        />
        <Metric label="Helper model" value={gateway.router.helperModel} />
        <Metric
          label="Tokens (today)"
          value={`${usage.totalTokens.toLocaleString()} in/out · ${usage.calls} calls`}
        />
        <Metric
          label="Avoided by cache"
          value={`${usage.avoidedTotalTokens.toLocaleString()} tokens · ${
            usage.cacheHits.completion ?? 0
          } completions`}
          tone="text-signal"
        />
        <Metric
          label="Est. cost"
          value={
            usage.priceConfigured && usage.estimatedCostUsd !== null
              ? `$${usage.estimatedCostUsd.toFixed(4)} (configured rates)`
              : "not priced"
          }
        />
        <Metric
          label="Budget remaining"
          value={
            usage.budgetRemaining === null
              ? "unlimited"
              : `${usage.budgetRemaining.toLocaleString()} / ${usage.dailyTokenBudget.toLocaleString()}`
          }
        />
        <Metric
          label="Circuit breakers"
          value={
            gateway.circuits.length === 0
              ? "none opened"
              : openCircuits.length === 0
                ? `${gateway.circuits.length} healthy`
                : openCircuits.map((circuit) => circuit.name).join(", ")
          }
          tone={openCircuits.length ? "text-ember" : "text-signal"}
        />
      </dl>

      <div className="overflow-hidden rounded-lg border border-line">
        <table className="w-full text-left">
          <thead className="bg-white/[0.02] font-mono text-[0.5rem] uppercase tracking-[0.1em] text-muted">
            <tr>
              <th className="px-3 py-2 font-normal">Cache tier</th>
              <th className="px-3 py-2 font-normal">Hits</th>
              <th className="px-3 py-2 font-normal">Misses</th>
              <th className="px-3 py-2 font-normal">Hit rate</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {tiers.map((tier) => (
              <tr key={tier} className="font-mono text-[0.5625rem]">
                <td className="px-3 py-1.5 text-paper-dim">{tier}</td>
                <td className="px-3 py-1.5 text-paper-dim">
                  {cache?.hits[tier] ?? 0}
                </td>
                <td className="px-3 py-1.5 text-paper-dim">
                  {cache?.misses[tier] ?? 0}
                </td>
                <td className="px-3 py-1.5 text-muted">
                  {cache && cache.hitRate[tier] !== undefined
                    ? `${(cache.hitRate[tier] * 100).toFixed(1)}%`
                    : "—"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <p className="font-mono text-[0.5rem] leading-5 text-muted">
        invalidations {cache?.invalidations ?? 0} · keys deleted{" "}
        {cache?.invalidatedKeys ?? 0} · last invalidation{" "}
        {cache?.lastInvalidationMs === null || cache?.lastInvalidationMs === undefined
          ? "—"
          : `${cache.lastInvalidationMs.toFixed(1)} ms`}
        {cache?.lastInvalidatedAt
          ? ` @ ${new Date(cache.lastInvalidatedAt).toLocaleTimeString()}`
          : ""}
        {" · "}webhook {gateway.webhookConfigured ? "configured" : "off"}
        {" · "}reconcile{" "}
        {gateway.reconcileIntervalSeconds > 0
          ? `every ${gateway.reconcileIntervalSeconds}s`
          : "off"}
      </p>
      {cache?.lastError ? (
        <p className="break-all font-mono text-[0.5rem] leading-5 text-ember/80">
          last cache error: {cache.lastError}
        </p>
      ) : null}
    </div>
  );
}

function Metric({
  label,
  value,
  tone,
}: {
  label: string;
  value: string;
  tone?: string;
}) {
  return (
    <div className="rounded-lg border border-line bg-ink px-3 py-2">
      <dt className="font-mono text-[0.5rem] uppercase tracking-[0.12em] text-muted">
        {label}
      </dt>
      <dd
        className={`mt-1 break-all font-mono text-[0.625rem] ${tone ?? "text-paper-dim"}`}
      >
        {value}
      </dd>
    </div>
  );
}

function ActionButton({
  label,
  icon: Icon,
  pending,
  disabled,
  onClick,
  primary,
}: {
  label: string;
  icon: typeof RefreshCw;
  pending: boolean;
  disabled: boolean;
  onClick: () => void;
  primary?: boolean;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      className={
        primary
          ? "inline-flex h-8 items-center gap-1.5 rounded-lg bg-signal px-2.5 font-mono text-[0.5rem] font-semibold uppercase tracking-[0.1em] text-ink transition-colors hover:bg-[#e5ff8f] disabled:opacity-50"
          : "inline-flex h-8 items-center gap-1.5 rounded-lg border border-line px-2.5 font-mono text-[0.5rem] uppercase tracking-[0.1em] text-paper-dim transition-colors hover:border-line-strong hover:text-paper disabled:opacity-50"
      }
    >
      {pending ? (
        <Loader2 className="size-3 animate-spin" aria-hidden="true" />
      ) : (
        <Icon className="size-3" aria-hidden="true" />
      )}
      {label}
    </button>
  );
}
