import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import {
  experience,
  focusAreas,
  navigation,
  nowItems,
  principles,
  projects,
  site,
  skillGroups,
} from "@/lib/site";

const snapshot = JSON.parse(
  readFileSync(
    new URL("../../../backend/content/portfolio.json", import.meta.url),
    "utf8",
  ),
) as {
  version: number;
  source: string;
  site: Record<string, unknown>;
  navigation: unknown;
  focusAreas: unknown;
  projects: unknown;
  experience: unknown;
  skillGroups: unknown;
  principles: unknown;
  nowItems: unknown;
};

/** Environment-derived fields are allowed to differ between generation and CI. */
function stableSite(value: Record<string, unknown>) {
  const clone = { ...value };
  for (const key of [
    "url",
    "email",
    "githubUsername",
    "githubUrl",
    "linkedinUrl",
    "xUrl",
    "resumeUrl",
  ]) {
    delete clone[key];
  }
  return clone;
}

describe("AI backend content snapshot", () => {
  it("was generated from the canonical site content", () => {
    expect(snapshot.version).toBe(1);
    expect(snapshot.source).toBe("portfolio/src/lib/site.ts");
    expect(stableSite(snapshot.site)).toEqual(stableSite(site));
    expect(snapshot.navigation).toEqual(navigation);
    expect(snapshot.focusAreas).toEqual(focusAreas);
    expect(snapshot.projects).toEqual(projects);
    expect(snapshot.experience).toEqual(experience);
    expect(snapshot.skillGroups).toEqual(skillGroups);
    expect(snapshot.principles).toEqual(principles);
    expect(snapshot.nowItems).toEqual(nowItems);
  });
});
