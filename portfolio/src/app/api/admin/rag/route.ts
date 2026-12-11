import { NextResponse } from "next/server";
import { z } from "zod";
import { getAdminSession } from "@/lib/auth";
import {
  getGatewayStatus,
  getRagEvals,
  getRagStatus,
  reconcileRag,
  startRagIngestion,
} from "@/lib/api/server";
import { checkRateLimit, getClientKey } from "@/lib/rate-limit";

export const maxDuration = 60;

const schema = z.object({
  action: z.enum(["ingest", "evals", "reconcile"]).default("ingest"),
  sources: z.array(z.enum(["resume", "github"])).min(1).max(2).optional(),
  force: z.boolean().optional(),
  k: z.number().int().min(1).max(10).optional(),
  judge: z.boolean().optional(),
});

export async function GET() {
  const session = await getAdminSession();
  if (!session) {
    return NextResponse.json({ error: "Unauthorized." }, { status: 401 });
  }

  const [status, gateway] = await Promise.all([getRagStatus(), getGatewayStatus()]);
  return NextResponse.json({ status, gateway });
}

export async function POST(request: Request) {
  const session = await getAdminSession();
  if (!session) {
    return NextResponse.json({ error: "Unauthorized." }, { status: 401 });
  }

  const limit = checkRateLimit(getClientKey(request, "admin-rag"), 6, 60_000);
  if (!limit.allowed) {
    return NextResponse.json(
      { error: "Too many RAG actions. Wait a minute." },
      { status: 429 },
    );
  }

  let payload: unknown = {};
  try {
    payload = await request.json();
  } catch {
    payload = {};
  }

  const parsed = schema.safeParse(payload);
  if (!parsed.success) {
    return NextResponse.json(
      { error: "Unknown RAG action." },
      { status: 400 },
    );
  }

  const { action } = parsed.data;

  if (action === "evals") {
    const report = await getRagEvals({
      k: parsed.data.k ?? 5,
      judge: parsed.data.judge ?? false,
    });
    if (!report) {
      return NextResponse.json(
        { error: "Retrieval evaluation did not run. Check the RAG backend." },
        { status: 503 },
      );
    }
    return NextResponse.json({ evals: report });
  }

  if (action === "reconcile") {
    const result = await reconcileRag();
    if (!result.ok) {
      return NextResponse.json(
        { error: result.error ?? "Reconciliation did not start." },
        { status: 503 },
      );
    }
    return NextResponse.json({ reconcile: result.result });
  }

  const result = await startRagIngestion(parsed.data.sources ?? ["resume", "github"], {
    force: parsed.data.force ?? false,
  });
  if (!result.ok) {
    return NextResponse.json(
      { error: result.error ?? "Ingestion could not start." },
      { status: 503 },
    );
  }

  return NextResponse.json({ ingest: result.result });
}
