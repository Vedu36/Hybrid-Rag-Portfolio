import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import {
  experience,
  focusAreas,
  navigation,
  nowItems,
  principles,
  projects,
  site,
  skillGroups,
} from "../src/lib/site";

const here = dirname(fileURLToPath(import.meta.url));
const target = resolve(here, "../../backend/content/portfolio.json");

const snapshot = {
  version: 1,
  source: "portfolio/src/lib/site.ts",
  site,
  navigation,
  focusAreas,
  projects,
  experience,
  skillGroups,
  principles,
  nowItems,
};

/**
 * Site identity fields are derived from deployment environment variables.
 * They must not make the drift check fail between a local export and CI.
 */
const ENV_DERIVED_SITE_KEYS = new Set([
  "url",
  "email",
  "githubUsername",
  "githubUrl",
  "linkedinUrl",
  "xUrl",
  "resumeUrl",
]);

function stable(value: unknown): unknown {
  if (!value || typeof value !== "object") return value;
  const clone = structuredClone(value) as { site?: Record<string, unknown> };
  if (clone.site && typeof clone.site === "object") {
    for (const key of ENV_DERIVED_SITE_KEYS) delete clone.site[key];
  }
  return clone;
}

const serialized = `${JSON.stringify(snapshot, null, 2)}\n`;

if (process.argv.includes("--check")) {
  let current: unknown = null;
  try {
    current = JSON.parse(readFileSync(target, "utf8"));
  } catch {
    current = null;
  }

  if (JSON.stringify(stable(current)) !== JSON.stringify(stable(snapshot))) {
    console.error(
      "The AI backend content snapshot is stale. Run `npm run content:export` in portfolio/.",
    );
    process.exit(1);
  }

  console.log("Content snapshot is current.");
} else {
  mkdirSync(dirname(target), { recursive: true });
  writeFileSync(target, serialized);
  console.log(`Wrote ${target}`);
}
