"use client";

import {
  Activity,
  CheckCircle2,
  Download,
  Loader2,
  RefreshCw,
  TriangleAlert,
} from "lucide-react";
import { useState } from "react";
import type { AiProbeResult } from "@/lib/api/types";
import type { GitHubDiagnostics } from "@/lib/github";

interface DiagnosticResponse {
  ai?: AiProbeResult;
  github?: GitHubDiagnostics;
  ranAt?: string;
  error?: string;
}

type Action = "all" | "ai" | "github";

export function OperationsPanel() {
  const [pending, setPending] = useState<Action | null>(null);
  const [revalidating, setRevalidating] = useState(false);
  const [result, setResult] = useState<DiagnosticResponse | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const run = async (action: Action) => {
    setPending(action);
    setError(null);
    setMessage(null);

    try {
      const response = await fetch("/api/admin/diagnostics", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action }),
      });
      const body = (await response.json()) as DiagnosticResponse;
      if (!response.ok) {
        throw new Error(body.error ?? "Diagnostics failed.");
      }
      setResult((current) => ({ ...current, ...body }));
      setMessage("Diagnostics completed.");
    } catch (caught) {
      setError(
        caught instanceof Error ? caught.message : "Diagnostics failed.",
      );
    } finally {
      setPending(null);
    }
  };

  const revalidate = async () => {
    setRevalidating(true);
    setError(null);
    setMessage(null);

    try {
      const response = await fetch("/api/admin/revalidate", {
        method: "POST",
      });
      const body = (await response.json()) as {
        ok?: boolean;
        error?: string;
        revalidatedAt?: string;
        aiContent?: {
          reloaded: boolean;
          content?: { projects: number };
          error?: string;
        };
      };
      if (!response.ok) {
        throw new Error(body.error ?? "Revalidation failed.");
      }

      const at = new Date(body.revalidatedAt ?? Date.now()).toLocaleTimeString();
      if (body.aiContent && !body.aiContent.reloaded) {
        setError(
          `Site cache revalidated at ${at}, but the AI backend content reload failed: ${
            body.aiContent.error ?? "unknown error"
          }`,
        );
        return;
      }

      setMessage(
        body.aiContent?.reloaded
          ? `Cache revalidated at ${at}. AI content reloaded with ${
              body.aiContent.content?.projects ?? "?"
            } projects.`
          : `Cache revalidated at ${at}.`,
      );
    } catch (caught) {
      setError(
        caught instanceof Error ? caught.message : "Revalidation failed.",
      );
    } finally {
      setRevalidating(false);
    }
  };

  return (
    <div className="rounded-xl border border-line bg-ink-card/50">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-5 py-4">
        <div className="flex items-center gap-2">
          <Activity className="size-4 text-signal" aria-hidden="true" />
          <h2 className="text-sm font-semibold text-paper">Operations</h2>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => run("all")}
            disabled={pending !== null}
            className="inline-flex h-9 items-center gap-2 rounded-lg bg-signal px-3 font-mono text-[0.5625rem] font-semibold uppercase tracking-[0.12em] text-ink transition-colors hover:bg-[#e5ff8f] disabled:opacity-50"
          >
            {pending === "all" ? (
              <Loader2 className="size-3.5 animate-spin" aria-hidden="true" />
            ) : (
              <Activity className="size-3.5" aria-hidden="true" />
            )}
            Run probes
          </button>
          <button
            type="button"
            onClick={() => run("ai")}
            disabled={pending !== null}
            className="inline-flex h-9 items-center gap-2 rounded-lg border border-line px-3 font-mono text-[0.5625rem] uppercase tracking-[0.1em] text-paper-dim transition-colors hover:border-line-strong hover:text-paper disabled:opacity-50"
          >
            AI
          </button>
          <button
            type="button"
            onClick={() => run("github")}
            disabled={pending !== null}
            className="inline-flex h-9 items-center gap-2 rounded-lg border border-line px-3 font-mono text-[0.5625rem] uppercase tracking-[0.1em] text-paper-dim transition-colors hover:border-line-strong hover:text-paper disabled:opacity-50"
          >
            GitHub
          </button>
        </div>
      </div>

      <div className="grid gap-3 p-5 sm:grid-cols-2">
        <ProbeCard
          title="AI provider"
          pending={pending === "ai" || pending === "all"}
          probe={result?.ai}
          empty="Run a probe to verify the endpoint and model."
          lines={(probe) => [
            `${probe.provider} / ${probe.model}`,
            probe.host,
            probe.modelAvailable === null
              ? "Model availability unknown"
              : probe.modelAvailable
                ? "Model found"
                : "Model not listed at endpoint",
          ]}
        />
        <ProbeCard
          title="GitHub API"
          pending={pending === "github" || pending === "all"}
          probe={result?.github}
          empty="Run a probe to check API reachability and rate limit."
          lines={(probe) => [
            `HTTP ${probe.status || "—"}`,
            probe.limit
              ? `${probe.remaining ?? "?"} / ${probe.limit} requests remaining`
              : "Rate limit not reported",
            `Latency ${probe.latencyMs} ms`,
          ]}
        />
      </div>

      <div className="flex flex-wrap items-center gap-3 border-t border-line px-5 py-4">
        <button
          type="button"
          onClick={revalidate}
          disabled={revalidating}
          className="inline-flex h-9 items-center gap-2 rounded-lg border border-line px-3 font-mono text-[0.5625rem] uppercase tracking-[0.1em] text-paper-dim transition-colors hover:border-line-strong hover:text-paper disabled:opacity-50"
        >
          {revalidating ? (
            <Loader2 className="size-3.5 animate-spin" aria-hidden="true" />
          ) : (
            <RefreshCw className="size-3.5" aria-hidden="true" />
          )}
          Revalidate cache
        </button>
        <a
          href="/api/admin/export"
          className="inline-flex h-9 items-center gap-2 rounded-lg border border-line px-3 font-mono text-[0.5625rem] uppercase tracking-[0.1em] text-paper-dim transition-colors hover:border-line-strong hover:text-paper"
        >
          <Download className="size-3.5" aria-hidden="true" />
          Export content
        </a>
        <span className="font-mono text-[0.5rem] uppercase tracking-[0.1em] text-muted">
          Protected actions · rate limited
        </span>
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
    </div>
  );
}

function ProbeCard<
  T extends { ok: boolean; latencyMs: number; error?: string | null },
>({
  title,
  pending,
  probe,
  empty,
  lines,
}: {
  title: string;
  pending: boolean;
  probe?: T;
  empty: string;
  lines: (probe: T) => string[];
}) {
  return (
    <div className="rounded-lg border border-line bg-ink p-4">
      <div className="flex items-center justify-between gap-3">
        <p className="font-mono text-[0.5625rem] uppercase tracking-[0.14em] text-muted">
          {title}
        </p>
        {pending ? (
          <Loader2 className="size-3.5 animate-spin text-muted" aria-hidden="true" />
        ) : probe ? (
          <span
            className={`inline-flex items-center gap-1.5 font-mono text-[0.5rem] uppercase tracking-[0.1em] ${
              probe.ok ? "text-signal" : "text-ember"
            }`}
          >
            <span
              className={`size-1.5 rounded-full ${
                probe.ok ? "bg-signal" : "bg-ember"
              }`}
            />
            {probe.ok ? "Online" : "Error"}
          </span>
        ) : (
          <span className="font-mono text-[0.5rem] uppercase tracking-[0.1em] text-muted">
            Not run
          </span>
        )}
      </div>

      {probe ? (
        <div className="mt-3 space-y-1">
          <p className="text-[0.6875rem] text-paper-dim">
            {probe.latencyMs} ms
          </p>
          {lines(probe).map((line) => (
            <p
              key={line}
              className="break-all font-mono text-[0.5625rem] leading-5 text-muted"
            >
              {line}
            </p>
          ))}
          {probe.error ? (
            <p className="mt-2 rounded border border-ember/20 bg-ember/[0.05] px-2 py-1.5 text-[0.5625rem] leading-5 text-ember">
              {probe.error}
            </p>
          ) : null}
        </div>
      ) : (
        <p className="mt-3 text-[0.6875rem] leading-5 text-muted">{empty}</p>
      )}
    </div>
  );
}
