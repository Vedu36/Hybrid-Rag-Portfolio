import { afterEach, describe, expect, it } from "vitest";
import {
  aiBackendUnavailableMessage,
  DEFAULT_AI_BACKEND_URL,
  getAiBackendToken,
  getAiBackendUrl,
  unavailableStatus,
} from "@/lib/api/config";

const keys = ["AI_BACKEND_URL", "AI_BACKEND_TOKEN"] as const;
const original = Object.fromEntries(keys.map((key) => [key, process.env[key]])) as Record<
  (typeof keys)[number],
  string | undefined
>;

afterEach(() => {
  for (const key of keys) {
    if (original[key] === undefined) delete process.env[key];
    else process.env[key] = original[key];
  }
});

describe("AI backend configuration", () => {
  it("defaults to the local service", () => {
    for (const key of keys) delete process.env[key];
    expect(getAiBackendUrl()).toBe(DEFAULT_AI_BACKEND_URL);
    expect(getAiBackendToken()).toBeNull();
  });

  it("normalizes the configured URL and token", () => {
    process.env.AI_BACKEND_URL = " https://ai.example.com/// ";
    process.env.AI_BACKEND_TOKEN = "  secret  ";
    expect(getAiBackendUrl()).toBe("https://ai.example.com");
    expect(getAiBackendToken()).toBe("secret");
  });

  it("builds a safe unavailable status without secrets", () => {
    process.env.AI_BACKEND_URL = "https://ai.example.com";
    const status = unavailableStatus();
    expect(status.reachable).toBe(false);
    expect(status.provider).toBe("unavailable");
    expect(status.backendHost).toBe("https://ai.example.com");
    expect(JSON.stringify(status)).not.toContain("token");
  });

  it("explains how to start the backend", () => {
    process.env.AI_BACKEND_URL = "http://127.0.0.1:8000";
    expect(aiBackendUnavailableMessage()).toContain("cd backend");
    expect(aiBackendUnavailableMessage()).toContain("http://127.0.0.1:8000");
  });
});
