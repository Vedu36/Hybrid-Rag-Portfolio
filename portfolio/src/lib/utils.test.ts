import { afterEach, describe, expect, it, vi } from "vitest";
import {
  absoluteUrl,
  cn,
  formatDate,
  formatRelativeDate,
  truncate,
} from "@/lib/utils";

const originalSiteUrl = process.env.NEXT_PUBLIC_SITE_URL;

afterEach(() => {
  vi.useRealTimers();
  if (originalSiteUrl === undefined) delete process.env.NEXT_PUBLIC_SITE_URL;
  else process.env.NEXT_PUBLIC_SITE_URL = originalSiteUrl;
});

describe("class names", () => {
  it("merges conflicting Tailwind utilities", () => {
    expect(cn("px-2", "px-4")).toBe("px-4");
    expect(cn("text-paper", false && "hidden", "mt-2")).toContain("text-paper");
  });
});

describe("date formatting", () => {
  it("formats dates in UTC", () => {
    expect(formatDate("2026-03-09T23:30:00Z")).toBe("Mar 9, 2026");
  });

  it("describes recent relative dates", () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-06-15T12:00:00Z"));

    expect(formatRelativeDate("2026-06-15T11:00:00Z")).toBe("today");
    expect(formatRelativeDate("2026-06-14T11:00:00Z")).toBe("yesterday");
    expect(formatRelativeDate("2026-06-10T12:00:00Z")).toBe("5 days ago");
    expect(formatRelativeDate("2026-05-01T12:00:00Z")).toMatch(/month/);
    expect(formatRelativeDate("2024-06-01T12:00:00Z")).toBe("2 years ago");
  });
});

describe("URLs and truncation", () => {
  it("builds absolute URLs from the configured site URL", () => {
    process.env.NEXT_PUBLIC_SITE_URL = "https://example.com/";
    expect(absoluteUrl("/projects")).toBe("https://example.com/projects");
    expect(absoluteUrl("about")).toBe("https://example.com/about");

    delete process.env.NEXT_PUBLIC_SITE_URL;
    expect(absoluteUrl("/")).toBe("http://localhost:3000/");
  });

  it("truncates only when needed", () => {
    expect(truncate("short", 10)).toBe("short");
    expect(truncate("a longer value", 8)).toHaveLength(8);
    expect(truncate("a longer value", 8).endsWith("…")).toBe(true);
  });
});
