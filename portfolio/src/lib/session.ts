import {
  createHash,
  createHmac,
  randomUUID,
  timingSafeEqual,
} from "node:crypto";

export const ADMIN_COOKIE = "portfolio_admin";
export const ADMIN_SESSION_SECONDS = 8 * 60 * 60;
const SESSION_SUBJECT = "portfolio-admin";

export interface AdminSession {
  sub: string;
  iat: number;
  exp: number;
  nonce: string;
}

function getSecret(): string | null {
  const secret = process.env.AUTH_SECRET?.trim();
  return secret && secret.length >= 32 ? secret : null;
}

export function isAdminConfigured(): boolean {
  return Boolean(process.env.ADMIN_PASSWORD?.trim() && getSecret());
}

function safeEqual(left: string, right: string): boolean {
  const leftHash = createHash("sha256").update(left).digest();
  const rightHash = createHash("sha256").update(right).digest();
  return timingSafeEqual(leftHash, rightHash);
}

export function verifyAdminPassword(candidate: string): boolean {
  const configured = process.env.ADMIN_PASSWORD?.trim();
  if (!configured) return false;
  return safeEqual(candidate, configured);
}

export function createAdminSessionToken(now = Date.now()): string | null {
  const secret = getSecret();
  if (!secret) return null;

  const issuedAt = Math.floor(now / 1000);
  const session: AdminSession = {
    sub: SESSION_SUBJECT,
    iat: issuedAt,
    exp: issuedAt + ADMIN_SESSION_SECONDS,
    nonce: randomUUID(),
  };

  const payload = Buffer.from(JSON.stringify(session)).toString("base64url");
  const signature = createHmac("sha256", secret)
    .update(payload)
    .digest("base64url");

  return `${payload}.${signature}`;
}

export function verifyAdminSessionToken(
  token: string | undefined | null,
  now = Date.now(),
): AdminSession | null {
  if (!token) return null;
  const secret = getSecret();
  if (!secret) return null;

  const parts = token.split(".");
  if (parts.length !== 2) return null;
  const [payload, signature] = parts;

  const expected = createHmac("sha256", secret)
    .update(payload)
    .digest("base64url");

  if (!safeEqual(signature, expected)) return null;

  try {
    const session = JSON.parse(
      Buffer.from(payload, "base64url").toString("utf8"),
    ) as Partial<AdminSession>;

    if (
      session.sub !== SESSION_SUBJECT ||
      typeof session.iat !== "number" ||
      typeof session.exp !== "number" ||
      typeof session.nonce !== "string"
    ) {
      return null;
    }

    if (session.exp * 1000 <= now) return null;
    return session as AdminSession;
  } catch {
    return null;
  }
}

export function sessionCookieOptions() {
  return {
    httpOnly: true,
    secure: process.env.NODE_ENV === "production",
    sameSite: "strict" as const,
    path: "/",
    maxAge: ADMIN_SESSION_SECONDS,
  };
}
