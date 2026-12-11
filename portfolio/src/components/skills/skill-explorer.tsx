"use client";

import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { useState } from "react";
import { ArrowUpRight } from "lucide-react";
import type { SkillGroup } from "@/lib/site";
import { cn } from "@/lib/utils";

export function SkillExplorer({ groups }: { groups: readonly SkillGroup[] }) {
  const [activeIndex, setActiveIndex] = useState(0);
  const reduceMotion = useReducedMotion();
  const active = groups[activeIndex] ?? groups[0];

  if (!active) return null;

  return (
    <div className="grid gap-8 lg:grid-cols-[0.8fr_1.2fr] lg:gap-16">
      <div
        className="flex flex-col gap-2"
        role="tablist"
        aria-label="Skill categories"
        aria-orientation="vertical"
      >
        {groups.map((group, index) => {
          const selected = index === activeIndex;
          return (
            <button
              key={group.title}
              type="button"
              role="tab"
              aria-selected={selected}
              aria-controls={`skill-panel-${index}`}
              id={`skill-tab-${index}`}
              onClick={() => setActiveIndex(index)}
              className={cn(
                "group relative flex items-center justify-between gap-5 rounded-xl border px-5 py-5 text-left transition-colors duration-300",
                selected
                  ? "border-line-strong bg-white/[0.04]"
                  : "border-transparent hover:border-line hover:bg-white/[0.02]",
              )}
            >
              <span className="flex items-center gap-4">
                <span className="font-mono text-[0.5625rem] tracking-[0.16em] text-signal/70">
                  {group.signal}
                </span>
                <span>
                  <span
                    className={cn(
                      "block text-lg font-semibold tracking-[-0.02em] transition-colors",
                      selected ? "text-paper" : "text-paper-dim",
                    )}
                  >
                    {group.title}
                  </span>
                  <span className="mt-1 block text-xs text-muted">
                    {group.items.length} capabilities
                  </span>
                </span>
              </span>
              <ArrowUpRight
                className={cn(
                  "size-4 transition-all",
                  selected
                    ? "text-signal"
                    : "text-muted opacity-0 group-hover:opacity-100",
                )}
                aria-hidden="true"
              />
              {selected ? (
                <motion.span
                  layoutId="skill-indicator"
                  className="absolute inset-y-3 left-0 w-px bg-signal"
                  transition={{ type: "spring", stiffness: 350, damping: 30 }}
                  aria-hidden="true"
                />
              ) : null}
            </button>
          );
        })}
      </div>

      <div
        className="relative min-h-[22rem] rounded-2xl border border-line bg-ink-card/45 p-6 md:p-9"
        role="tabpanel"
        id={`skill-panel-${activeIndex}`}
        aria-labelledby={`skill-tab-${activeIndex}`}
      >
        <div
          className="pointer-events-none absolute right-0 top-0 size-48 opacity-30 blur-3xl"
          style={{
            background:
              "radial-gradient(circle, rgba(217,255,99,0.16), transparent 70%)",
          }}
          aria-hidden="true"
        />
        <AnimatePresence mode="wait" initial={false}>
          <motion.div
            key={active.title}
            initial={reduceMotion ? false : { opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            exit={reduceMotion ? { opacity: 1 } : { opacity: 0, y: -8 }}
            transition={{ duration: 0.35, ease: [0.16, 1, 0.3, 1] }}
            className="relative"
          >
            <span className="font-mono text-[0.5625rem] uppercase tracking-[0.16em] text-signal/70">
              {active.signal} / {active.title}
            </span>
            <p className="mt-4 max-w-xl text-pretty text-xl leading-8 tracking-[-0.02em] text-paper md:text-2xl">
              {active.description}
            </p>

            <ul className="mt-8 grid gap-px overflow-hidden rounded-xl border border-line bg-line sm:grid-cols-2">
              {active.items.map((item) => (
                <li
                  key={item}
                  className="bg-ink px-4 py-3.5 text-[0.8125rem] text-paper-dim transition-colors hover:bg-ink-card"
                >
                  <span className="mr-2 font-mono text-[0.5rem] text-signal/60">
                    ↳
                  </span>
                  {item}
                </li>
              ))}
            </ul>
          </motion.div>
        </AnimatePresence>
      </div>
    </div>
  );
}
