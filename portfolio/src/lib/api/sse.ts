import type { ChatEvent } from "@/lib/api/types";

function parseEvent(data: string): ChatEvent {
  let payload: unknown;
  try {
    payload = JSON.parse(data);
  } catch {
    throw new Error("The assistant stream sent malformed data.");
  }

  if (
    !payload ||
    typeof payload !== "object" ||
    !("type" in payload) ||
    typeof (payload as { type?: unknown }).type !== "string"
  ) {
    throw new Error("The assistant stream sent an unknown event.");
  }

  return payload as ChatEvent;
}

/**
 * Parse a `text/event-stream` response into typed chat events.
 *
 * Handles chunk boundaries, CRLF normalization, multiple `data:` lines, and
 * the final block that arrives without a trailing blank line.
 */
export async function consumeChatStream(
  response: Response,
  onEvent: (event: ChatEvent) => void,
): Promise<void> {
  if (!response.body) {
    throw new Error("The assistant returned no stream.");
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  const dispatch = (block: string) => {
    const data = block
      .split("\n")
      .filter((line) => line.startsWith("data:"))
      .map((line) => line.slice(5).trimStart())
      .join("\n")
      .trim();

    if (!data || data === "[DONE]") return;
    onEvent(parseEvent(data));
  };

  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, "\n");
      const blocks = buffer.split("\n\n");
      buffer = blocks.pop() ?? "";
      for (const block of blocks) dispatch(block);
    }

    if (buffer.trim()) {
      dispatch(buffer.replace(/\r\n/g, "\n"));
    }
  } catch (error) {
    await reader.cancel().catch(() => undefined);
    throw error;
  } finally {
    reader.releaseLock();
  }
}
