import type { Metadata } from "next";
import { getFeedbackSummary, getOpsHistory } from "@/lib/api/server";
import { LiveOpsPanel } from "@/components/admin/live-ops-panel";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Live operations",
  robots: { index: false, follow: false },
};

export default async function AdminOpsPage() {
  const [history, feedback] = await Promise.all([
    getOpsHistory(),
    getFeedbackSummary(),
  ]);

  return (
    <div className="space-y-8">
      <header>
        <p className="font-mono text-[0.5rem] uppercase tracking-[0.16em] text-muted">
          Phase 5 observability
        </p>
        <h1 className="mt-1 text-xl font-semibold text-paper">
          Real-time AI operations
        </h1>
        <p className="mt-2 max-w-2xl text-sm leading-6 text-paper-dim">
          Follow each request as it moves through retrieval, reranking, caching,
          the model gateway, agent routing, tools, and approvals. History is a
          bounded in-process buffer; prompts, answers, and retrieved text never
          enter a trace.
        </p>
      </header>

      <LiveOpsPanel initial={history} feedback={feedback} />
    </div>
  );
}
