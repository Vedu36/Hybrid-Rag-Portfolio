import { describe, expect, it } from "vitest";
import { buildResumePdf } from "@/lib/resume-pdf";

describe("resume generation", () => {
  it("produces a real PDF document", async () => {
    const bytes = await buildResumePdf();
    const header = new TextDecoder().decode(bytes.slice(0, 5));

    expect(bytes.byteLength).toBeGreaterThan(1_000);
    expect(header).toBe("%PDF-");
  });

  it("produces a complete PDF container", async () => {
    const first = await buildResumePdf();
    const second = await buildResumePdf();

    for (const bytes of [first, second]) {
      const text = new TextDecoder().decode(bytes);
      expect(text.startsWith("%PDF-")).toBe(true);
      expect(text.trimEnd().endsWith("%%EOF")).toBe(true);
    }
  });
});
