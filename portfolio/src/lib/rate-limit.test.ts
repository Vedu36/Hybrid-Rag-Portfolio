import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  checkRateLimit,
  checkRateLimitAsync,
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

  afterEach(() => {
    vi.unstubAllEnvs();
    vi.unstubAllGlobals();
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

  it("falls back to the in-process limiter without Upstash", async () => {
    vi.stubEnv("UPSTASH_REDIS_REST_URL", "");
    vi.stubEnv("UPSTASH_REDIS_REST_TOKEN", "");

    expect((await checkRateLimitAsync("chat:ip", 1, 60_000)).allowed).toBe(true);
    expect((await checkRateLimitAsync("chat:ip", 1, 60_000)).allowed).toBe(false);
  });

  it("uses an Upstash pipeline when configured", async () => {
    vi.stubEnv("UPSTASH_REDIS_REST_URL", "https://redis.example.test");
    vi.stubEnv("UPSTASH_REDIS_REST_TOKEN", "token");

    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      expect(String(input)).toBe("https://redis.example.test/pipeline");
      expect(init?.method).toBe("POST");
      expect(init?.headers).toMatchObject({
        Authorization: "Bearer token",
      });
      return new Response(
        JSON.stringify([{ result: 3 }, { result: 1 }, { result: 120_000 }]),
        { status: 200 },
      );
    });
    vi.stubGlobal("fetch", fetchMock);

    const before = Date.now();
    const result = await checkRateLimitAsync("chat:ip", 2, 60_000);
    expect(fetchMock).toHaveBeenCalledOnce();
    expect(result.allowed).toBe(false);
    expect(result.remaining).toBe(0);
    expect(result.resetAt).toBeGreaterThanOrEqual(before + 119_000);
  });

  it("falls back when Upstash is unreachable", async () => {
    vi.stubEnv("UPSTASH_REDIS_REST_URL", "https://redis.example.test");
    vi.stubEnv("UPSTASH_REDIS_REST_TOKEN", "token");
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => {
        throw new Error("network down");
      }),
    );

    expect((await checkRateLimitAsync("login:ip", 1, 60_000)).allowed).toBe(true);
    expect((await checkRateLimitAsync("login:ip", 1, 60_000)).allowed).toBe(false);
  });
});
