export interface RateLimitResult {
  allowed: boolean;
  remaining: number;
  resetAt: number;
  limit: number;
}

interface Bucket {
  count: number;
  resetAt: number;
}

const buckets = new Map<string, Bucket>();
const MAX_BUCKETS = 5_000;

function pruneExpired(now: number) {
  if (buckets.size < MAX_BUCKETS) return;
  for (const [key, bucket] of buckets) {
    if (bucket.resetAt <= now) buckets.delete(key);
  }
}

export function checkRateLimit(
  key: string,
  limit: number,
  windowMs: number,
  now = Date.now(),
): RateLimitResult {
  pruneExpired(now);

  const existing = buckets.get(key);
  if (!existing || existing.resetAt <= now) {
    const resetAt = now + windowMs;
    buckets.set(key, { count: 1, resetAt });
    return { allowed: true, remaining: limit - 1, resetAt, limit };
  }

  if (existing.count >= limit) {
    return {
      allowed: false,
      remaining: 0,
      resetAt: existing.resetAt,
      limit,
    };
  }

  existing.count += 1;
  return {
    allowed: true,
    remaining: limit - existing.count,
    resetAt: existing.resetAt,
    limit,
  };
}

export function getClientKey(request: Request, scope: string): string {
  const forwarded = request.headers.get("x-forwarded-for");
  const ip =
    forwarded?.split(",")[0]?.trim() ||
    request.headers.get("x-real-ip") ||
    "local";
  return `${scope}:${ip}`;
}

interface UpstashReply {
  result?: unknown;
  error?: string;
}

/**
 * Distributed fixed-window limiter backed by Upstash Redis REST.
 *
 * Falls back to the in-process limiter when Upstash is not configured or the
 * call fails, so a local run and a Redis outage both keep the site available.
 * The fallback is per instance; production should configure Upstash.
 */
export async function checkRateLimitAsync(
  key: string,
  limit: number,
  windowMs: number,
): Promise<RateLimitResult> {
  const url = process.env.UPSTASH_REDIS_REST_URL?.trim().replace(/\/+$/, "");
  const token = process.env.UPSTASH_REDIS_REST_TOKEN?.trim();
  if (!url || !token) {
    return checkRateLimit(key, limit, windowMs);
  }

  try {
    const redisKey = `portfolio-ratelimit:${key}`;
    const response = await fetch(`${url}/pipeline`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${token}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify([
        ["INCR", redisKey],
        ["PEXPIRE", redisKey, windowMs, "NX"],
        ["PTTL", redisKey],
      ]),
      cache: "no-store",
    });
    if (!response.ok) throw new Error(`Upstash returned ${response.status}.`);

    const replies = (await response.json()) as UpstashReply[];
    const count = Number(replies[0]?.result);
    if (!Number.isFinite(count) || count < 1) {
      throw new Error("Upstash returned an invalid counter.");
    }
    const ttl = Number(replies[2]?.result);
    const resetAt =
      Date.now() + (Number.isFinite(ttl) && ttl > 0 ? ttl : windowMs);

    return {
      allowed: count <= limit,
      remaining: Math.max(0, limit - count),
      resetAt,
      limit,
    };
  } catch {
    return checkRateLimit(key, limit, windowMs);
  }
}

export function resetRateLimitsForTests() {
  buckets.clear();
}
