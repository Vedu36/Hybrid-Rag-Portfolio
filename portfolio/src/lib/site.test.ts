import { describe, expect, it } from "vitest";
import {
  getAdjacentProjects,
  getProject,
  getProjectCategories,
  projects,
  selectedProjectSlugs,
} from "@/lib/site";

describe("site content", () => {
  it("has unique slugs and repository names", () => {
    const slugs = projects.map((project) => project.slug);
    const repos = projects.map((project) => project.repo);

    expect(new Set(slugs).size).toBe(slugs.length);
    expect(new Set(repos).size).toBe(repos.length);
  });

  it("points every project at a real GitHub repository name", () => {
    for (const project of projects) {
      expect(project.repo).toMatch(/^[A-Za-z0-9_.-]+$/);
      expect(project.repo.length).toBeGreaterThan(2);
    }
  });

  it("gives each case study the content the UI renders", () => {
    for (const project of projects) {
      expect(project.approach.length).toBeGreaterThanOrEqual(2);
      expect(project.architecture).toHaveLength(4);
      expect(project.decisions.length).toBeGreaterThanOrEqual(2);
      expect(project.highlights.length).toBeGreaterThanOrEqual(2);
      expect(project.stack.length).toBeGreaterThanOrEqual(3);
      expect(project.summary.length).toBeGreaterThan(40);
    }
  });

  it("looks up projects by slug", () => {
    const [first] = projects;
    expect(getProject(first!.slug)).toBe(first);
    expect(getProject("does-not-exist")).toBeUndefined();
  });

  it("wraps adjacent navigation around the project list", () => {
    const first = projects[0]!;
    const last = projects[projects.length - 1]!;

    expect(getAdjacentProjects(first.slug).next).toBe(projects[1]);
    expect(getAdjacentProjects(first.slug).previous).toBe(last);
    expect(getAdjacentProjects(last.slug).next).toBe(first);
    expect(getAdjacentProjects("missing")).toEqual({
      previous: undefined,
      next: undefined,
    });
  });

  it("derives categories without duplicates", () => {
    const categories = getProjectCategories();
    expect(new Set(categories).size).toBe(categories.length);
    expect(categories.length).toBeGreaterThan(2);
  });

  it("only marks featured projects as selected", () => {
    expect(selectedProjectSlugs.length).toBeGreaterThan(0);
    for (const slug of selectedProjectSlugs) {
      expect(getProject(slug)?.featured).toBe(true);
    }
  });
});
