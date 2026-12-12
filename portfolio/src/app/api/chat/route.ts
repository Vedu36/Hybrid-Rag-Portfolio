import { z } from "zod";
import { checkRateLimitAsync, getClientKey } from "@/lib/rate-limit";
import {
  aiBackendUnavailableMessage,
  backendChatResponse,
  readErrorDetail,
} from "@/lib/api/server";

export const maxDuration = 60;

const messageSchema = z.object({
  role: z.enum(["user", "assistant"]),
  content: z.string().trim().min(1).max(4_000),
});

const requestSchema = z.object({
  messages: z.array(messageSchema).min(1).max(20),
  conversationId: z
    .string()
    .trim()
    .max(64)
    .regex(/^[A-Za-z0-9_-]+$/, "Use letters, numbers, hyphens, or underscores.")
    .optional(),
});

const sseHeaders = {
  "Content-Type": "text/event-stream; charset=utf-8",
  "Cache-Control": "no-cache, no-transform",
  Connection: "keep-alive",
  "X-Accel-Buffering": "no",
} as const;

function sseError(message: string): Response {
  const body = `data: ${JSON.stringify({ type: "error", message })}\n\n`;
  return new Response(body, { status: 200, headers: sseHeaders });
}

export function GET() {
  return Response.json(
    {
      configured: Boolean(process.env.AI_BACKEND_URL?.trim()),
      transport: "next-proxy",
      endpoint: "/api/chat",
    },
    { headers: { "Cache-Control": "no-store" } },
  );
}

export async function POST(request: Request) {
  const contentType = request.headers.get("content-type") ?? "";
  if (!contentType.includes("application/json")) {
    return Response.json(
      { error: "Expected application/json." },
      { status: 415 },
    );
  }

  const limit = await checkRateLimitAsync(getClientKey(request, "chat"), 20, 60_000);
  if (!limit.allowed) {
    return Response.json(
      {
        error:
          "Too many messages. Wait a minute before continuing the conversation.",
      },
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

  const parsed = requestSchema.safeParse(payload);
  if (!parsed.success) {
    return Response.json(
      {
        error:
          "Invalid messages. Send 1–20 messages with user/assistant roles, each under 4,000 characters.",
      },
      { status: 400 },
    );
  }

  const totalLength = parsed.data.messages.reduce(
    (total, message) => total + message.content.length,
    0,
  );
  if (totalLength > 16_000) {
    return Response.json(
      { error: "Conversation is too long. Clear it and start again." },
      { status: 413 },
    );
  }

  const messages = parsed.data.messages.slice(-12);
  const lastUserMessage = [...messages]
    .reverse()
    .find((message) => message.role === "user");

  if (!lastUserMessage) {
    return Response.json(
      { error: "The conversation needs a user message." },
      { status: 400 },
    );
  }

  let upstream: Response;
  try {
    upstream = await backendChatResponse(
      { conversationId: parsed.data.conversationId, messages },
      request.signal,
    );
  } catch {
    return sseError(aiBackendUnavailableMessage());
  }

  if (!upstream.ok) {
    const detail = await readErrorDetail(upstream);
    return sseError(
      `The AI backend returned HTTP ${upstream.status}${detail ? `: ${detail}` : ""}`,
    );
  }

  if (!upstream.body) {
    return sseError("The AI backend returned an empty stream.");
  }

  return new Response(upstream.body, {
    status: 200,
    headers: {
      ...sseHeaders,
      ...(upstream.headers.get("X-Trace-Id")
        ? { "X-Trace-Id": upstream.headers.get("X-Trace-Id") as string }
        : {}),
    },
  });
}
