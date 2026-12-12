import { getAdminSession } from "@/lib/auth";
import { backendOpsStream } from "@/lib/api/server";
import { checkRateLimit, getClientKey } from "@/lib/rate-limit";

export const dynamic = "force-dynamic";
export const maxDuration = 300;

const sseHeaders = {
  "Content-Type": "text/event-stream; charset=utf-8",
  "Cache-Control": "no-cache, no-transform",
  Connection: "keep-alive",
  "X-Accel-Buffering": "no",
} as const;

export async function GET(request: Request) {
  const session = await getAdminSession();
  if (!session) {
    return Response.json({ error: "Unauthorized." }, { status: 401 });
  }

  const limit = checkRateLimit(
    getClientKey(request, "admin-ops-stream"),
    10,
    60_000,
  );
  if (!limit.allowed) {
    return Response.json(
      { error: "Too many live operations connections. Try again shortly." },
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

  let upstream: Response;
  try {
    upstream = await backendOpsStream(request.signal);
  } catch {
    return Response.json(
      { error: "Live operations are unavailable from the AI backend." },
      { status: 503 },
    );
  }

  if (!upstream.ok) {
    return Response.json(
      { error: `AI backend returned HTTP ${upstream.status}.` },
      { status: 502 },
    );
  }
  if (!upstream.body) {
    return Response.json(
      { error: "The AI backend returned an empty operations stream." },
      { status: 502 },
    );
  }

  return new Response(upstream.body, {
    status: 200,
    headers: sseHeaders,
  });
}
