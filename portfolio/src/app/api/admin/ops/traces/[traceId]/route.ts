import { NextResponse } from "next/server";
import { z } from "zod";
import { getAdminSession } from "@/lib/auth";
import { getOpsTrace } from "@/lib/api/server";
import { checkRateLimit, getClientKey } from "@/lib/rate-limit";

export const dynamic = "force-dynamic";

const traceIdSchema = z.string().regex(/^[a-f0-9]{32}$/);

export async function GET(
  request: Request,
  { params }: { params: Promise<{ traceId: string }> },
) {
  const session = await getAdminSession();
  if (!session) {
    return NextResponse.json({ error: "Unauthorized." }, { status: 401 });
  }

  const limit = checkRateLimit(
    getClientKey(request, "admin-ops-trace"),
    120,
    60_000,
  );
  if (!limit.allowed) {
    return NextResponse.json(
      { error: "Too many trace requests. Try again shortly." },
      {
        status: 429,
        headers: {
          "Retry-After": String(
            Math.max(1, Math.ceil((limit.resetAt - Date.now()) / 1000)),
          ),
        },
      },
    );
  }

  const parsed = traceIdSchema.safeParse((await params).traceId);
  if (!parsed.success) {
    return NextResponse.json({ error: "Invalid trace id." }, { status: 400 });
  }

  const trace = await getOpsTrace(parsed.data);
  if (!trace) {
    return NextResponse.json(
      { error: "This trace is no longer in the bounded history." },
      { status: 404 },
    );
  }

  return NextResponse.json(trace, {
    headers: { "Cache-Control": "no-store" },
  });
}
