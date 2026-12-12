import { NextResponse } from "next/server";
import { getAdminSession } from "@/lib/auth";
import { getFeedbackSummary } from "@/lib/api/server";
import { checkRateLimit, getClientKey } from "@/lib/rate-limit";

export const dynamic = "force-dynamic";

export async function GET(request: Request) {
  const session = await getAdminSession();
  if (!session) {
    return NextResponse.json({ error: "Unauthorized." }, { status: 401 });
  }

  const limit = checkRateLimit(
    getClientKey(request, "admin-feedback"),
    60,
    60_000,
  );
  if (!limit.allowed) {
    return NextResponse.json(
      { error: "Too many feedback requests. Try again shortly." },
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

  const summary = await getFeedbackSummary();
  if (!summary) {
    return NextResponse.json(
      { error: "Visitor feedback is unavailable from the AI backend." },
      { status: 503 },
    );
  }
  return NextResponse.json(summary, {
    headers: { "Cache-Control": "no-store" },
  });
}
