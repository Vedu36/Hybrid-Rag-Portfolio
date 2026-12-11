"use client";

import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { useRef, useState } from "react";
import { ArrowRight, Lightbulb, Target } from "lucide-react";
import type { Project } from "@/lib/site";
import { cn } from "@/lib/utils";
import { ArchitectureMap } from "@/components/projects/architecture-map";

const tabs = [
  { id: "overview", label: "Overview" },
  { id: "architecture", label: "Architecture" },
  { id: "decisions", label: "Decisions" },
] as const;

type TabId = (typeof tabs)[number]["id"];

export function CaseStudyTabs({ project }: { project: Project }) {
  const [active, setActive] = useState<TabId>("overview");
  const reduceMotion = useReducedMotion();
  const tabRefs = useRef<Array<HTMLButtonElement | null>>([]);

  const onKeyDown = (event: React.KeyboardEvent, index: number) => {
    if (event.key !== "ArrowRight" && event.key !== "ArrowLeft") return;
    event.preventDefault();
    const nextIndex =
      event.key === "ArrowRight"
        ? (index + 1) % tabs.length
        : (index - 1 + tabs.length) % tabs.length;
    const next = tabs[nextIndex];
    if (!next) return;
    setActive(next.id);
    tabRefs.current[nextIndex]?.focus();
  };

  return (
    <div>
      <div
        className="flex gap-1 border-b border-line"
        role="tablist"
        aria-label="Case study sections"
      >
        {tabs.map((tab, index) => {
          const selected = active === tab.id;
          return (
            <button
              key={tab.id}
              ref={(node) => {
                tabRefs.current[index] = node;
              }}
              type="button"
              role="tab"
              id={`case-tab-${tab.id}`}
              aria-selected={selected}
              aria-controls={`case-panel-${tab.id}`}
              tabIndex={selected ? 0 : -1}
              onClick={() => setActive(tab.id)}
              onKeyDown={(event) => onKeyDown(event, index)}
              className={cn(
                "relative px-4 py-3.5 font-mono text-[0.625rem] uppercase tracking-[0.14em] transition-colors sm:px-5",
                selected ? "text-paper" : "text-muted hover:text-paper-dim",
              )}
            >
              <span className="relative z-10">{tab.label}</span>
              {selected ? (
                <motion.span
                  layoutId="case-tab-active"
                  className="absolute inset-x-2 bottom-0 h-px bg-signal"
                  transition={{ type: "spring", stiffness: 400, damping: 32 }}
                  aria-hidden="true"
                />
              ) : null}
            </button>
          );
        })}
      </div>

      <AnimatePresence mode="wait" initial={false}>
        <motion.div
          key={active}
          role="tabpanel"
          id={`case-panel-${active}`}
          aria-labelledby={`case-tab-${active}`}
          initial={reduceMotion ? false : { opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          exit={reduceMotion ? { opacity: 1 } : { opacity: 0, y: -6 }}
          transition={{ duration: 0.35, ease: [0.16, 1, 0.3, 1] }}
          className="pt-8"
        >
          {active === "overview" ? (
            <div className="grid gap-10 lg:grid-cols-[0.9fr_1.1fr] lg:gap-16">
              <div>
                <div className="flex items-center gap-2 font-mono text-[0.5625rem] uppercase tracking-[0.16em] text-signal/75">
                  <Target className="size-3.5" aria-hidden="true" />
                  The problem
                </div>
                <p className="mt-5 text-pretty text-lg leading-8 tracking-[-0.01em] text-paper md:text-xl">
                  {project.problem}
                </p>
                <div className="mt-8 flex items-center gap-2 font-mono text-[0.5625rem] uppercase tracking-[0.16em] text-signal/75">
                  <Lightbulb className="size-3.5" aria-hidden="true" />
                  The response
                </div>
                <ol className="mt-5 space-y-4 border-t border-line">
                  {project.approach.map((item, index) => (
                    <li
                      key={item}
                      className="flex items-start gap-4 border-b border-line pb-4"
                    >
                      <span className="mt-0.5 font-mono text-[0.5625rem] tracking-[0.14em] text-signal/70">
                        0{index + 1}
                      </span>
                      <p className="text-sm leading-7 text-paper-dim">{item}</p>
                    </li>
                  ))}
                </ol>
              </div>

              <div>
                <div className="flex items-center gap-2 font-mono text-[0.5625rem] uppercase tracking-[0.16em] text-signal/75">
                  <ArrowRight className="size-3.5" aria-hidden="true" />
                  What matters here
                </div>
                <div className="mt-5 grid gap-px overflow-hidden rounded-xl border border-line bg-line">
                  {project.highlights.map((highlight) => (
                    <div
                      key={highlight.title}
                      className="bg-ink p-5 transition-colors hover:bg-ink-card"
                    >
                      <h4 className="text-sm font-semibold text-paper">
                        {highlight.title}
                      </h4>
                      <p className="mt-1.5 text-xs leading-6 text-muted">
                        {highlight.detail}
                      </p>
                    </div>
                  ))}
                </div>

                <div className="mt-6 rounded-xl border border-line bg-white/[0.02] p-5">
                  <p className="font-mono text-[0.5625rem] uppercase tracking-[0.16em] text-muted">
                    Status
                  </p>
                  <p className="mt-2 text-sm text-paper-dim">{project.status}</p>
                  <p className="mt-3 font-mono text-[0.625rem] leading-5 text-muted">
                    Code and current repository metadata are shown alongside
                    this case study. Where the project is a foundation or
                    prototype, the status says so.
                  </p>
                </div>
              </div>
            </div>
          ) : null}

          {active === "architecture" ? (
            <div>
              <p className="max-w-2xl text-pretty text-lg leading-8 tracking-[-0.01em] text-paper">
                A compact view of the request path. The goal is not a diagram
                for its own sake; it is to make the boundary between model,
                retrieval, and application logic explicit.
              </p>
              <div className="mt-8">
                <ArchitectureMap
                  steps={project.architecture}
                  accent={project.accent}
                />
              </div>
            </div>
          ) : null}

          {active === "decisions" ? (
            <div className="max-w-4xl">
              <p className="max-w-2xl text-pretty text-lg leading-8 tracking-[-0.01em] text-paper">
                Every system is a set of trade-offs. These are the ones that
                shaped this build, including the cost of each choice.
              </p>
              <div className="mt-7 border-t border-line">
                {project.decisions.map((decision, index) => (
                  <details
                    key={decision.question}
                    className="group border-b border-line"
                    open={index === 0}
                  >
                    <summary className="flex cursor-pointer list-none items-center justify-between gap-5 py-5 [&::-webkit-details-marker]:hidden">
                      <span className="flex items-start gap-4">
                        <span className="mt-1 font-mono text-[0.5625rem] tracking-[0.14em] text-signal/70">
                          0{index + 1}
                        </span>
                        <span className="text-sm font-medium text-paper">
                          {decision.question}
                        </span>
                      </span>
                      <span className="grid size-6 shrink-0 place-items-center rounded-full border border-line text-muted transition-transform group-open:rotate-45">
                        +
                      </span>
                    </summary>
                    <div className="grid gap-5 pb-6 pl-9 md:grid-cols-2 md:pl-10">
                      <div>
                        <p className="font-mono text-[0.5rem] uppercase tracking-[0.16em] text-signal/70">
                          Choice
                        </p>
                        <p className="mt-2 text-xs leading-6 text-paper-dim">
                          {decision.choice}
                        </p>
                      </div>
                      <div>
                        <p className="font-mono text-[0.5rem] uppercase tracking-[0.16em] text-ember/80">
                          Trade-off
                        </p>
                        <p className="mt-2 text-xs leading-6 text-muted">
                          {decision.tradeoff}
                        </p>
                      </div>
                    </div>
                  </details>
                ))}
              </div>
            </div>
          ) : null}
        </motion.div>
      </AnimatePresence>
    </div>
  );
}
