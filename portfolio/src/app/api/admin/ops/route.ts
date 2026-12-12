import { NextResponse } from "next/server";
import { getAdminSession } from "@/lib/auth";
import { getOpsHistory } from "@/lib/api/server";
import { checkRateLimit, getClientKey } from "@/lib/rate-limit";

export const dynamic = "force-dynamic";

export async function GET(request: Request) {
  const session = await getAdminSession();
  if (!session) {
    return NextResponse.json({ error: "Unauthorized." }, { status: 401 });
  }

  const limit = checkRateLimit(getClientKey(request, "admin-ops"), 120, 60_000);
  if (!limit.allowed) {
    return NextResponse.json(
      { error: "Too many operations requests. Try again shortly." },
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

  const history = await getOpsHistory();
  if (!history) {
    return NextResponse.json(
      { error: "Live operations are unavailable from the AI backend." },
      { status: 503 },
    );
  }

  return NextResponse.json(history, {
    headers: { "Cache-Control": "no-store" },
  });
}
