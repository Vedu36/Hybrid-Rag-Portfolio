"use client";

import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { Search, X } from "lucide-react";
import { useDeferredValue, useMemo, useState } from "react";
import type { Project, ProjectCategory } from "@/lib/site";
import { cn } from "@/lib/utils";
import { ProjectCard } from "@/components/projects/project-card";

type Filter = "All" | ProjectCategory;

export function ProjectExplorer({
  projects,
  categories,
}: {
  projects: readonly Project[];
  categories: readonly ProjectCategory[];
}) {
  const [filter, setFilter] = useState<Filter>("All");
  const [query, setQuery] = useState("");
  const deferredQuery = useDeferredValue(query);
  const reduceMotion = useReducedMotion();

  const filtered = useMemo(() => {
    const normalized = deferredQuery.trim().toLowerCase();
    return projects.filter((project) => {
      const matchesFilter = filter === "All" || project.category === filter;
      const matchesQuery =
        !normalized ||
        `${project.title} ${project.summary} ${project.kicker} ${project.stack.join(" ")}`
          .toLowerCase()
          .includes(normalized);
      return matchesFilter && matchesQuery;
    });
  }, [deferredQuery, filter, projects]);

  return (
    <div>
      <div className="flex flex-col gap-4 border-y border-line py-4 md:flex-row md:items-center md:justify-between">
        <div
          className="flex flex-wrap gap-1.5"
          role="group"
          aria-label="Filter projects by category"
        >
          {(["All", ...categories] as const).map((category) => (
            <button
              key={category}
              type="button"
              aria-pressed={filter === category}
              onClick={() => setFilter(category)}
              className={cn(
                "relative rounded-full border px-3.5 py-2 font-mono text-[0.5625rem] uppercase tracking-[0.12em] transition-colors",
                filter === category
                  ? "border-signal bg-signal text-ink"
                  : "border-line text-paper-dim hover:border-line-strong hover:text-paper",
              )}
            >
              {category}
            </button>
          ))}
        </div>

        <label className="relative flex h-10 items-center gap-2 rounded-full border border-line bg-white/[0.025] px-3.5 md:w-64">
          <Search className="size-3.5 shrink-0 text-muted" aria-hidden="true" />
          <span className="sr-only">Search projects</span>
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Search systems..."
            className="min-w-0 flex-1 bg-transparent text-xs text-paper outline-none placeholder:text-muted/70"
            type="search"
            autoComplete="off"
          />
          {query ? (
            <button
              type="button"
              onClick={() => setQuery("")}
              className="text-muted transition-colors hover:text-paper"
              aria-label="Clear search"
            >
              <X className="size-3.5" aria-hidden="true" />
            </button>
          ) : null}
        </label>
      </div>

      <div className="mt-4 flex items-center justify-between font-mono text-[0.5625rem] uppercase tracking-[0.12em] text-muted">
        <span>
          {filtered.length} {filtered.length === 1 ? "system" : "systems"}
        </span>
        <span>{filter === "All" ? "All categories" : filter}</span>
      </div>

      <motion.div layout className="mt-8 grid gap-5 md:grid-cols-2">
        <AnimatePresence mode="popLayout" initial={false}>
          {filtered.map((project, index) => (
            <motion.div
              key={project.slug}
              layout
              initial={reduceMotion ? false : { opacity: 0, scale: 0.985 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={reduceMotion ? { opacity: 1 } : { opacity: 0, scale: 0.985 }}
              transition={{ duration: 0.3, ease: [0.16, 1, 0.3, 1] }}
              className="h-full"
            >
              <ProjectCard project={project} index={index} />
            </motion.div>
          ))}
        </AnimatePresence>
      </motion.div>

      {filtered.length === 0 ? (
        <div className="mt-8 rounded-2xl border border-dashed border-line px-6 py-16 text-center">
          <p className="text-sm text-paper-dim">
            No projects match that filter.
          </p>
          <button
            type="button"
            onClick={() => {
              setFilter("All");
              setQuery("");
            }}
            className="mt-4 font-mono text-[0.625rem] uppercase tracking-[0.12em] text-signal"
          >
            Reset filters
          </button>
        </div>
      ) : null}
    </div>
  );
}
