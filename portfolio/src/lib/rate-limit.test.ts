import { beforeEach, describe, expect, it } from "vitest";
import {
  checkRateLimit,
  getClientKey,
  resetRateLimitsForTests,
} from "@/lib/rate-limit";

function requestWith(headers: Record<string, string>): Request {
  return new Request("https://example.test/", { headers });
}

describe("rate limiting", () => {
  beforeEach(() => {
    resetRateLimitsForTests();
  });

  it("allows requests up to the limit, then blocks", () => {
    const now = 1_000_000;

    expect(checkRateLimit("chat:1", 2, 60_000, now).allowed).toBe(true);
    expect(checkRateLimit("chat:1", 2, 60_000, now).allowed).toBe(true);

    const blocked = checkRateLimit("chat:1", 2, 60_000, now + 1);
    expect(blocked.allowed).toBe(false);
    expect(blocked.remaining).toBe(0);
    expect(blocked.resetAt).toBe(now + 60_000);
  });

  it("keeps independent buckets per key", () => {
    const now = 1_000_000;
    checkRateLimit("chat:a", 1, 60_000, now);
    checkRateLimit("chat:a", 1, 60_000, now);

    expect(checkRateLimit("chat:a", 1, 60_000, now).allowed).toBe(false);
    expect(checkRateLimit("chat:b", 1, 60_000, now).allowed).toBe(true);
  });

  it("starts a fresh window after reset", () => {
    const now = 1_000_000;
    checkRateLimit("login", 1, 10_000, now);
    expect(checkRateLimit("login", 1, 10_000, now).allowed).toBe(false);
    expect(checkRateLimit("login", 1, 10_000, now + 10_001).allowed).toBe(true);
  });

  it("derives a stable client key from forwarded headers", () => {
    expect(
      getClientKey(
        requestWith({ "x-forwarded-for": "203.0.113.7, 10.0.0.1" }),
        "chat",
      ),
    ).toBe("chat:203.0.113.7");

    expect(getClientKey(requestWith({ "x-real-ip": "198.51.100.2" }), "chat")).toBe(
      "chat:198.51.100.2",
    );

    expect(getClientKey(requestWith({}), "chat")).toBe("chat:local");
  });
});
