import { describe, expect, it } from "vitest";
import { consumeChatStream } from "@/lib/api/sse";
import type { ChatEvent } from "@/lib/api/types";

function responseFromChunks(chunks: string[]): Response {
  const encoder = new TextEncoder();
  const stream = new ReadableStream<Uint8Array>({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(encoder.encode(chunk));
      controller.close();
    },
  });
  return new Response(stream);
}

describe("SSE chat stream parser", () => {
  it("parses events split across chunk boundaries", async () => {
    const events: ChatEvent[] = [];
    await consumeChatStream(
      responseFromChunks([
        'data: {"type":"meta","retrieved":["crm-sql-copilot"],"provider":"ollama",',
        '"model":"llama3.2","conversationId":"abc","contentSource":"file"}\n\n',
        'data: {"type":"delta","text":"Hel',
        'lo"}\n\n',
        'data: {"type":"done"}\n\n',
      ]),
      (event) => events.push(event),
    );

    expect(events.map((event) => event.type)).toEqual(["meta", "delta", "done"]);
    expect(events[1]).toEqual({ type: "delta", text: "Hello" });
  });

  it("normalizes CRLF and ignores keep-alive blanks", async () => {
    const events: ChatEvent[] = [];
    await consumeChatStream(
      responseFromChunks([
        "\r\n",
        'data: {"type":"delta","text":"a"}\r\n\r\n',
        'data: {"type":"delta","text":"b"}\r\n\r\n',
      ]),
      (event) => events.push(event),
    );

    expect(events).toEqual([
      { type: "delta", text: "a" },
      { type: "delta", text: "b" },
    ]);
  });

  it("dispatches a final block without a trailing blank line", async () => {
    const events: ChatEvent[] = [];
    await consumeChatStream(
      responseFromChunks(['data: {"type":"done"}']),
      (event) => events.push(event),
    );
    expect(events).toEqual([{ type: "done" }]);
  });

  it("surfaces verified citations and abstention", async () => {
    const events: ChatEvent[] = [];
    await consumeChatStream(
      responseFromChunks([
        'data: {"type":"meta","retrieved":["chunk-1"],"provider":"groq","model":"llama-3.3-70b-versatile","conversationId":null,"contentSource":"hybrid-rag","retrievalMode":"hybrid","rerankMode":"llm"}\n\n',
        'data: {"type":"citations","citations":[{"index":1,"chunkId":"chunk-1","title":"Overview","documentTitle":"SQL RAG Chatbot","sourceType":"github","sourceLabel":"GitHub @Vedu36","uri":"https://github.com/Vedu36/SQL_RAG_ChatBot","snippet":"retrieval"}]}\n\n',
        'data: {"type":"abstained","reason":"insufficient_evidence"}\n\n',
        'data: {"type":"done"}\n\n',
      ]),
      (event) => events.push(event),
    );

    expect(events.map((event) => event.type)).toEqual([
      "meta",
      "citations",
      "abstained",
      "done",
    ]);
    const citations = events[1];
    expect(citations.type === "citations" && citations.citations[0].chunkId).toBe(
      "chunk-1",
    );
    expect(events[2]).toEqual({
      type: "abstained",
      reason: "insufficient_evidence",
    });
  });

  it("rejects malformed payloads", async () => {
    await expect(
      consumeChatStream(responseFromChunks(["data: not-json\n\n"]), () => undefined),
    ).rejects.toThrow("malformed");
  });

  it("rejects a response without a body", async () => {
    await expect(consumeChatStream(new Response(null), () => undefined)).rejects.toThrow(
      "no stream",
    );
  });
});
