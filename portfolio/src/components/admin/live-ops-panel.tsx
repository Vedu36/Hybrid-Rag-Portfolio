"use client";

import {
  Activity,
  CircleAlert,
  Loader2,
  MessageSquareQuote,
  Radio,
  RefreshCw,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import type {
  FeedbackSummary,
  OpsHistory,
  OpsStreamEvent,
  OpsSummary,
  OpsTrace,
  OpsTraceEvent,
  OpsTraceSummary,
} from "@/lib/api/types";
import { cn } from "@/lib/utils";

interface LiveOpsPanelProps {
  initial: OpsHistory | null;
  feedback: FeedbackSummary | null;
}

type Connection = "connecting" | "live" | "offline";

const MAX_LIVE_EVENTS = 120;

function formatTime(value: string | null): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return date.toLocaleTimeString("en-GB", {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

function formatDuration(value: number | null): string {
  if (value === null) return "—";
  if (value < 1_000) return `${value} ms`;
  return `${(value / 1_000).toFixed(2)} s`;
}

function statusTone(status: string): string {
  if (status === "error") return "text-rose-300";
  if (status === "hit" || status === "ok" || status === "completed") {
    return "text-emerald-300";
  }
  if (status === "miss" || status === "pending" || status === "requested") {
    return "text-amber-300";
  }
  return "text-slate-300";
}

function codeTone(code: number | null): string {
  if (code === null) return "border-slate-700 text-slate-300";
  if (code >= 500) return "border-rose-500/40 text-rose-300";
  if (code >= 400) return "border-amber-500/40 text-amber-300";
  return "border-emerald-500/40 text-emerald-300";
}

export function LiveOpsPanel({ initial, feedback: initialFeedback }: LiveOpsPanelProps) {
  const [summary, setSummary] = useState<OpsSummary | null>(
    initial?.summary ?? null,
  );
  const [traces, setTraces] = useState<OpsTraceSummary[]>(
    initial?.traces ?? [],
  );
  const [feedback, setFeedback] = useState<FeedbackSummary | null>(
    initialFeedback,
  );
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<OpsTrace | null>(null);
  const [detailPending, setDetailPending] = useState(false);
  const [liveEvents, setLiveEvents] = useState<OpsTraceEvent[]>([]);
  const [connection, setConnection] = useState<Connection>("connecting");
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(
    initial ? null : "Live operations are unavailable from the AI backend.",
  );

  const refresh = useCallback(async () => {
    setRefreshing(true);
    try {
      const [historyResponse, feedbackResponse] = await Promise.all([
        fetch("/api/admin/ops", { cache: "no-store" }),
        fetch("/api/admin/feedback", { cache: "no-store" }),
      ]);
      if (!historyResponse.ok) {
        setError("Live operations are unavailable from the AI backend.");
        return;
      }
      const history = (await historyResponse.json()) as OpsHistory;
      setSummary(history.summary);
      setTraces(history.traces);
      if (feedbackResponse.ok) {
        setFeedback((await feedbackResponse.json()) as FeedbackSummary);
      }
      setError(null);
    } catch {
      setError("Could not refresh the operations snapshot.");
    } finally {
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    const source = new EventSource("/api/admin/ops/stream");
    source.onopen = () => {
      setConnection("live");
      setError(null);
    };
    source.onerror = () => setConnection("offline");
    source.onmessage = (message) => {
      let payload: OpsStreamEvent;
      try {
        payload = JSON.parse(message.data) as OpsStreamEvent;
      } catch {
        return;
      }

      if (payload.type === "summary") {
        const nextSummary = { ...payload } as OpsSummary & { type?: string };
        delete nextSummary.type;
        setSummary(nextSummary);
        return;
      }

      if (payload.type === "trace-event") {
        const event = { ...payload } as OpsTraceEvent & { type?: string };
        delete event.type;
        setLiveEvents((current) =>
          [event, ...current.filter((item) => item.id !== event.id)].slice(
            0,
            MAX_LIVE_EVENTS,
          ),
        );
        setDetail((current) => {
          if (!current || current.id !== event.traceId) return current;
          if (current.events.some((item) => item.id === event.id)) return current;
          return {
            ...current,
            eventCount: current.eventCount + 1,
            events: [...current.events, event],
          };
        });
        return;
      }

      if (payload.type === "trace-end") {
        setTraces((current) =>
          [
            payload.trace,
            ...current.filter((item) => item.id !== payload.trace.id),
          ].slice(0, 50),
        );
      }
    };

    return () => source.close();
  }, []);

  useEffect(() => {
    const timer = window.setInterval(() => void refresh(), 15_000);
    return () => window.clearInterval(timer);
  }, [refresh]);

  const selectTrace = async (traceId: string) => {
    setSelectedId(traceId);
    setDetail(null);
    setDetailPending(true);
    try {
      const response = await fetch(`/api/admin/ops/traces/${traceId}`, {
        cache: "no-store",
      });
      if (!response.ok) {
        setError("This trace is no longer in the bounded history.");
        return;
      }
      setDetail((await response.json()) as OpsTrace);
    } catch {
      setError("Could not load this trace.");
    } finally {
      setDetailPending(false);
    }
  };

  const errors = summary?.eventsByStatus.error ?? 0;
  const events = detail?.events ?? liveEvents;
  const detailTitle = detail
    ? `${detail.method} ${detail.path}`
    : "Live event feed";

  const language = useMemo(() => {
    if (!summary) return "Unavailable";
    return connection === "live" ? "Streaming" : "History only";
  }, [connection, summary]);

  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <Radio
              className={cn(
                "size-4",
                connection === "live" ? "text-emerald-400" : "text-slate-500",
              )}
              aria-hidden="true"
            />
            <h2 className="text-lg font-semibold text-white">
              Live operations
            </h2>
            <span className="rounded-full border border-line px-2 py-0.5 font-mono text-[0.6rem] uppercase tracking-[0.14em] text-slate-400">
              {language}
            </span>
          </div>
          <p className="mt-1 max-w-2xl text-sm text-slate-400">
            Sanitized request traces stream from the AI backend. Prompts,
            answers, retrieved text, and session identifiers are never recorded.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void refresh()}
          className="inline-flex items-center gap-2 rounded-lg border border-line px-3 py-2 text-sm text-slate-300 transition hover:border-signal/40 hover:text-white"
        >
          {refreshing ? (
            <Loader2 className="size-4 animate-spin" aria-hidden="true" />
          ) : (
            <RefreshCw className="size-4" aria-hidden="true" />
          )}
          Refresh
        </button>
      </div>

      {error ? (
        <div
          role="status"
          className="flex items-start gap-3 rounded-xl border border-amber-500/30 bg-amber-500/[0.06] p-4 text-sm text-amber-200"
        >
          <CircleAlert className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
          <span>{error}</span>
        </div>
      ) : null}

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
        <Metric
          label="Stored traces"
          value={
            summary
              ? `${summary.storedTraces} / ${summary.capacity}`
              : "—"
          }
        />
        <Metric label="p50 latency" value={formatDuration(summary?.latencyMs.p50 ?? null)} />
        <Metric label="p95 latency" value={formatDuration(summary?.latencyMs.p95 ?? null)} />
        <Metric
          label="Error events"
          value={summary ? String(errors) : "—"}
          tone={errors > 0 ? "text-rose-300" : undefined}
        />
        <Metric
          label="Langfuse"
          value={
            summary?.langfuse.enabled
              ? `${summary.langfuse.exported ?? 0} exported · ${
                  summary.langfuse.dropped ?? 0
                } dropped`
              : "Off"
          }
        />
      </div>

      <section className="rounded-2xl border border-line bg-ink/60 px-4 py-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-sm font-medium text-white">
            <MessageSquareQuote className="size-4 text-signal" aria-hidden="true" />
            Visitor feedback
          </div>
          <span className="font-mono text-[0.6rem] uppercase tracking-[0.14em] text-slate-500">
            {feedback && feedback.total > 0
              ? `${feedback.total} responses`
              : "No responses yet"}
          </span>
        </div>
        {feedback && feedback.total > 0 ? (
          <div className="mt-3 grid gap-3 lg:grid-cols-[minmax(0,0.8fr)_minmax(0,1.2fr)]">
            <div className="grid grid-cols-3 gap-2">
              <Metric
                label="Avg rating"
                value={
                  feedback.averageRating === null
                    ? "—"
                    : feedback.averageRating.toFixed(2)
                }
              />
              <Metric
                label="Helpful"
                value={
                  feedback.helpfulRate === null
                    ? "—"
                    : `${Math.round(feedback.helpfulRate * 100)}%`
                }
              />
              <Metric
                label="With comment"
                value={String(feedback.commentCount)}
              />
            </div>
            <ul className="max-h-40 space-y-2 overflow-y-auto">
              {feedback.recent.map((entry) => (
                <li
                  key={entry.id}
                  className="rounded-lg border border-line/70 bg-white/[0.02] px-3 py-2"
                >
                  <div className="flex items-center gap-2 font-mono text-[0.6rem] text-slate-400">
                    <span className={statusTone(entry.helpful ? "ok" : "error")}>
                      {entry.rating}/5
                    </span>
                    {entry.reason ? <span>· {entry.reason}</span> : null}
                    <span className="ml-auto">{formatTime(entry.createdAt)}</span>
                  </div>
                  {entry.comment ? (
                    <p className="mt-1 whitespace-pre-wrap text-xs text-slate-300">
                      {entry.comment}
                    </p>
                  ) : null}
                </li>
              ))}
            </ul>
          </div>
        ) : (
          <p className="mt-2 text-xs text-slate-500">
            Helpful/unhelpful votes from the assistant appear here with average
            rating and optional comments. Feedback never blocks an answer.
          </p>
        )}
      </section>

      <div className="grid gap-4 xl:grid-cols-[minmax(0,0.95fr)_minmax(0,1.35fr)]">
        <div className="rounded-2xl border border-line bg-ink/60">
          <div className="flex items-center justify-between gap-2 border-b border-line px-4 py-3">
            <div className="flex items-center gap-2 text-sm font-medium text-white">
              <Activity className="size-4 text-signal" aria-hidden="true" />
              Recent requests
            </div>
            <span className="text-xs text-slate-500">
              latency sample {summary?.latencyMs.sampleSize ?? 0}
            </span>
          </div>
          <ul className="max-h-[32rem] divide-y divide-line overflow-y-auto">
            {traces.length === 0 ? (
              <li className="px-4 py-8 text-center text-sm text-slate-500">
                No requests recorded yet. Send a chat message and it will appear
                here.
              </li>
            ) : null}
            {traces.map((trace) => (
              <li key={trace.id}>
                <button
                  type="button"
                  onClick={() => void selectTrace(trace.id)}
                  className={cn(
                    "flex w-full items-center gap-3 px-4 py-3 text-left transition hover:bg-white/[0.03]",
                    selectedId === trace.id && "bg-signal/[0.06]",
                  )}
                >
                  <span
                    className={cn(
                      "inline-flex min-w-14 justify-center rounded-md border px-1.5 py-0.5 font-mono text-[0.6rem]",
                      codeTone(trace.statusCode),
                    )}
                  >
                    {trace.statusCode ?? "open"}
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block truncate font-mono text-xs text-slate-200">
                      {trace.method} {trace.path}
                    </span>
                    <span className="mt-0.5 block text-[0.68rem] text-slate-500">
                      {formatTime(trace.startedAt)} · {trace.eventCount} events
                      {trace.error ? ` · ${trace.error}` : ""}
                    </span>
                  </span>
                  <span className="shrink-0 font-mono text-[0.68rem] text-slate-400">
                    {formatDuration(trace.durationMs)}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </div>

        <div className="rounded-2xl border border-line bg-ink/60">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-4 py-3">
            <div className="text-sm font-medium text-white">{detailTitle}</div>
            {detail ? (
              <div className="flex items-center gap-2 text-[0.68rem] text-slate-500">
                <span>{formatTime(detail.startedAt)}</span>
                <span>·</span>
                <span>{formatDuration(detail.durationMs)}</span>
                <span>·</span>
                <span>{detail.eventCount} events</span>
              </div>
            ) : (
              <span className="text-[0.68rem] text-slate-500">
                Last {Math.min(liveEvents.length, MAX_LIVE_EVENTS)} events
              </span>
            )}
          </div>
          {detailPending ? (
            <div className="flex items-center justify-center gap-2 px-4 py-16 text-sm text-slate-400">
              <Loader2 className="size-4 animate-spin" aria-hidden="true" />
              Loading trace…
            </div>
          ) : (
            <ol className="max-h-[32rem] divide-y divide-line overflow-y-auto">
              {events.length === 0 ? (
                <li className="px-4 py-16 text-center text-sm text-slate-500">
                  No events yet. Live events appear here as requests run.
                </li>
              ) : null}
              {events.map((event) => (
                <li key={event.id} className="px-4 py-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="rounded bg-white/[0.04] px-1.5 py-0.5 font-mono text-[0.6rem] uppercase tracking-[0.12em] text-slate-400">
                      {event.kind}
                    </span>
                    <span className="font-mono text-xs text-slate-200">
                      {event.name}
                    </span>
                    <span
                      className={cn(
                        "font-mono text-[0.65rem]",
                        statusTone(event.status),
                      )}
                    >
                      {event.status}
                    </span>
                    <span className="ml-auto font-mono text-[0.65rem] text-slate-500">
                      {formatTime(event.at)}
                      {event.durationMs !== null
                        ? ` · ${formatDuration(event.durationMs)}`
                        : ""}
                    </span>
                  </div>
                  {Object.keys(event.attributes).length > 0 ? (
                    <div className="mt-1.5 flex flex-wrap gap-1">
                      {Object.entries(event.attributes).map(([key, value]) => (
                        <span
                          key={key}
                          className="rounded border border-line px-1.5 py-0.5 font-mono text-[0.6rem] text-slate-400"
                        >
                          {key}={String(value)}
                        </span>
                      ))}
                    </div>
                  ) : null}
                </li>
              ))}
            </ol>
          )}
        </div>
      </div>
    </section>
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
    <div className="rounded-xl border border-line bg-white/[0.02] px-4 py-3">
      <p className="font-mono text-[0.6rem] uppercase tracking-[0.16em] text-slate-500">
        {label}
      </p>
      <p className={cn("mt-1 text-sm font-medium text-white", tone)}>{value}</p>
    </div>
  );
}
