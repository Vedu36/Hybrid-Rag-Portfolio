import { NextResponse } from "next/server";
import { z } from "zod";
import {
  checkRateLimitAsync,
  getClientKey,
} from "@/lib/rate-limit";
import {
  ADMIN_COOKIE,
  createAdminSessionToken,
  isAdminConfigured,
  sessionCookieOptions,
  verifyAdminPassword,
} from "@/lib/session";

export const maxDuration = 15;

const schema = z.object({
  password: z.string().min(1).max(1_000),
});

export async function POST(request: Request) {
  const contentType = request.headers.get("content-type") ?? "";
  if (!contentType.includes("application/json")) {
    return NextResponse.json(
      { error: "Expected application/json." },
      { status: 415 },
    );
  }

  if (!isAdminConfigured()) {
    return NextResponse.json(
      {
        error:
          "Admin access is not configured. Set ADMIN_PASSWORD and AUTH_SECRET (32+ characters).",
      },
      { status: 503 },
    );
  }

  const limit = await checkRateLimitAsync(
    getClientKey(request, "admin-login"),
    5,
    10 * 60_000,
  );

  if (!limit.allowed) {
    return NextResponse.json(
      { error: "Too many attempts. Try again later." },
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

  let payload: unknown;
  try {
    payload = await request.json();
  } catch {
    return NextResponse.json({ error: "Invalid JSON body." }, { status: 400 });
  }

  const parsed = schema.safeParse(payload);
  if (!parsed.success) {
    return NextResponse.json(
      { error: "A password is required." },
      { status: 400 },
    );
  }

  if (!verifyAdminPassword(parsed.data.password)) {
    await new Promise((resolve) => setTimeout(resolve, 350));
    return NextResponse.json(
      { error: "The password is incorrect." },
      { status: 401 },
    );
  }

  const token = createAdminSessionToken();
  if (!token) {
    return NextResponse.json(
      { error: "The session could not be created." },
      { status: 500 },
    );
  }

  const response = NextResponse.json({ ok: true });
  response.cookies.set(ADMIN_COOKIE, token, sessionCookieOptions());
  return response;
}
