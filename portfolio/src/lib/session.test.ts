import { afterEach, beforeEach, describe, expect, it } from "vitest";
import {
  ADMIN_SESSION_SECONDS,
  createAdminSessionToken,
  isAdminConfigured,
  verifyAdminPassword,
  verifyAdminSessionToken,
} from "@/lib/session";

const SECRET = "0123456789abcdef0123456789abcdef";
const PASSWORD = "correct horse battery staple";

const originalSecret = process.env.AUTH_SECRET;
const originalPassword = process.env.ADMIN_PASSWORD;

describe("admin session tokens", () => {
  beforeEach(() => {
    process.env.AUTH_SECRET = SECRET;
    process.env.ADMIN_PASSWORD = PASSWORD;
  });

  afterEach(() => {
    if (originalSecret === undefined) delete process.env.AUTH_SECRET;
    else process.env.AUTH_SECRET = originalSecret;

    if (originalPassword === undefined) delete process.env.ADMIN_PASSWORD;
    else process.env.ADMIN_PASSWORD = originalPassword;
  });

  it("reports configuration only when both values are present", () => {
    expect(isAdminConfigured()).toBe(true);

    delete process.env.ADMIN_PASSWORD;
    expect(isAdminConfigured()).toBe(false);

    process.env.ADMIN_PASSWORD = PASSWORD;
    process.env.AUTH_SECRET = "too-short";
    expect(isAdminConfigured()).toBe(false);
  });

  it("compares the admin password without leaking length differences", () => {
    expect(verifyAdminPassword(PASSWORD)).toBe(true);
    expect(verifyAdminPassword("wrong")).toBe(false);
    expect(verifyAdminPassword("")).toBe(false);

    delete process.env.ADMIN_PASSWORD;
    expect(verifyAdminPassword(PASSWORD)).toBe(false);
  });

  it("creates a signed token that verifies", () => {
    const now = Date.now();
    const token = createAdminSessionToken(now);
    expect(token).toBeTypeOf("string");

    const session = verifyAdminSessionToken(token, now + 1_000);
    expect(session).not.toBeNull();
    expect(session?.sub).toBe("portfolio-admin");
    expect(session?.exp).toBe(Math.floor(now / 1000) + ADMIN_SESSION_SECONDS);
  });

  it("rejects expired tokens", () => {
    const now = Date.now();
    const token = createAdminSessionToken(now);
    const afterExpiry = now + (ADMIN_SESSION_SECONDS + 1) * 1000;

    expect(verifyAdminSessionToken(token, afterExpiry)).toBeNull();
  });

  it("rejects a tampered signature or payload", () => {
    const token = createAdminSessionToken(Date.now());
    const [payload, signature] = token!.split(".");

    expect(
      verifyAdminSessionToken(`${payload}.${signature!.slice(0, -2)}aa`),
    ).toBeNull();

    const decoded = JSON.parse(
      Buffer.from(payload!, "base64url").toString("utf8"),
    ) as { exp: number };
    decoded.exp += 60 * 60;
    const forgedPayload = Buffer.from(JSON.stringify(decoded)).toString(
      "base64url",
    );
    expect(verifyAdminSessionToken(`${forgedPayload}.${signature}`)).toBeNull();
  });

  it("rejects tokens signed with a different secret", () => {
    const token = createAdminSessionToken(Date.now());
    process.env.AUTH_SECRET = "ffffffffffffffffffffffffffffffff";
    expect(verifyAdminSessionToken(token)).toBeNull();
  });

  it("returns null when no secret is configured", () => {
    const token = createAdminSessionToken(Date.now());
    delete process.env.AUTH_SECRET;

    expect(createAdminSessionToken()).toBeNull();
    expect(verifyAdminSessionToken(token)).toBeNull();
  });

  it("rejects malformed tokens", () => {
    expect(verifyAdminSessionToken(undefined)).toBeNull();
    expect(verifyAdminSessionToken("")).toBeNull();
    expect(verifyAdminSessionToken("one-part")).toBeNull();
    expect(verifyAdminSessionToken("a.b.c")).toBeNull();
  });
});
