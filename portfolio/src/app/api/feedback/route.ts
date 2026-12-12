import { z } from "zod";
import { checkRateLimitAsync, getClientKey } from "@/lib/rate-limit";
import { submitFeedback } from "@/lib/api/server";

const feedbackSchema = z
  .object({
    rating: z.number().int().min(1).max(5),
    reason: z
      .enum(["inaccurate", "slow", "unhelpful", "other"])
      .optional(),
    comment: z.string().trim().max(500).optional(),
    traceId: z
      .string()
      .regex(/^[a-f0-9]{32}$/)
      .optional(),
    conversationId: z
      .string()
      .trim()
      .max(64)
      .regex(/^[A-Za-z0-9_-]+$/)
      .optional(),
  })
  .strict();

export async function POST(request: Request) {
  const contentType = request.headers.get("content-type") ?? "";
  if (!contentType.includes("application/json")) {
    return Response.json({ error: "Expected application/json." }, { status: 415 });
  }

  const limit = await checkRateLimitAsync(
    getClientKey(request, "feedback"),
    10,
    60_000,
  );
  if (!limit.allowed) {
    return Response.json(
      { error: "Too much feedback. Try again shortly." },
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
    return Response.json({ error: "Invalid JSON body." }, { status: 400 });
  }

  const parsed = feedbackSchema.safeParse(payload);
  if (!parsed.success) {
    return Response.json(
      { error: "Invalid feedback. Send a rating from 1 to 5 and optional details." },
      { status: 400 },
    );
  }

  const result = await submitFeedback(parsed.data);
  if (!result.ok) {
    return Response.json(
      { error: result.error ?? "Feedback could not be saved." },
      { status: 503 },
    );
  }
  return Response.json({ accepted: true }, { status: 201 });
}
