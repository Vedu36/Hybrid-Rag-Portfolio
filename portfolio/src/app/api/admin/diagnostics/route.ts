import { NextResponse } from "next/server";
import { z } from "zod";
import { getAdminSession } from "@/lib/auth";
import { probeBackendAi } from "@/lib/api/server";
import { probeGitHub } from "@/lib/github";
import { checkRateLimit, getClientKey } from "@/lib/rate-limit";

export const maxDuration = 30;

const schema = z.object({
  action: z.enum(["ai", "github", "all"]).default("all"),
});

export async function POST(request: Request) {
  const session = await getAdminSession();
  if (!session) {
    return NextResponse.json({ error: "Unauthorized." }, { status: 401 });
  }

  const limit = checkRateLimit(
    getClientKey(request, "admin-diagnostics"),
    12,
    60_000,
  );
  if (!limit.allowed) {
    return NextResponse.json(
      { error: "Too many probes. Wait a minute." },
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
      { error: "Unknown diagnostic action." },
      { status: 400 },
    );
  }

  const { action } = parsed.data;

  if (action === "ai") {
    return NextResponse.json({ ai: await probeBackendAi() });
  }

  if (action === "github") {
    return NextResponse.json({ github: await probeGitHub() });
  }

  const [ai, github] = await Promise.all([
    probeBackendAi(),
    probeGitHub(),
  ]);

  return NextResponse.json({
    ai,
    github,
    ranAt: new Date().toISOString(),
  });
}
