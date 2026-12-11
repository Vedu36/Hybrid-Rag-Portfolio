"use client";

import dynamic from "next/dynamic";
import { motion, useReducedMotion } from "motion/react";
import { ArrowUpRight, Boxes, GitBranch, ShieldCheck } from "lucide-react";
import { site } from "@/lib/site";

const NeuralScene = dynamic(
  () => import("@/components/graphics/neural-scene").then((mod) => mod.NeuralScene),
  {
    ssr: false,
    loading: () => (
      <div className="absolute inset-0 grid place-items-center">
        <div className="size-48 animate-pulse rounded-full bg-signal/[0.04] blur-2xl" />
      </div>
    ),
  },
);

const floatingLabels = [
  {
    label: "retrieval",
    className: "left-[8%] top-[25%]",
    icon: Boxes,
    delay: 0.8,
  },
  {
    label: "policy",
    className: "right-[6%] top-[40%]",
    icon: ShieldCheck,
    delay: 0.95,
  },
  {
    label: "orchestration",
    className: "bottom-[28%] left-[12%]",
    icon: GitBranch,
    delay: 1.1,
  },
];

export function HeroVisual() {
  const reduceMotion = useReducedMotion();

  return (
    <div className="relative mx-auto aspect-square w-full max-w-[34rem]">
      <div
        className="absolute inset-[8%] rounded-full opacity-55 blur-3xl"
        style={{
          background:
            "radial-gradient(circle, rgba(217,255,99,0.16), rgba(159,180,255,0.06) 45%, transparent 70%)",
        }}
        aria-hidden="true"
      />
      <div className="absolute inset-0 rounded-[2.2rem] border border-line bg-white/[0.015]" />
      <div className="absolute inset-4 overflow-hidden rounded-[1.8rem] border border-line bg-ink-soft/40">
        <div
          className="absolute inset-0 opacity-[0.22]"
          style={{
            backgroundImage:
              "linear-gradient(rgba(242,242,233,0.12) 1px, transparent 1px), linear-gradient(90deg, rgba(242,242,233,0.12) 1px, transparent 1px)",
            backgroundSize: "42px 42px",
            maskImage:
              "radial-gradient(circle at center, black 20%, transparent 72%)",
          }}
          aria-hidden="true"
        />
        <NeuralScene className="absolute inset-0" />

        <div
          className="absolute inset-0 bg-[radial-gradient(circle_at_50%_50%,transparent_35%,rgba(6,7,6,0.55)_100%)]"
          aria-hidden="true"
        />

        <motion.div
          className="absolute left-1/2 top-1/2 h-[46%] w-px -translate-x-1/2 -translate-y-1/2 bg-gradient-to-b from-transparent via-signal/20 to-transparent"
          animate={reduceMotion ? undefined : { rotate: 360 }}
          transition={{ duration: 28, repeat: Infinity, ease: "linear" }}
          aria-hidden="true"
        />

        {floatingLabels.map((item) => {
          const Icon = item.icon;
          return (
            <motion.span
              key={item.label}
              className={`absolute hidden items-center gap-1.5 rounded-full border border-line bg-ink/75 px-3 py-1.5 font-mono text-[0.5625rem] uppercase tracking-[0.14em] text-paper-dim backdrop-blur-md sm:inline-flex ${item.className}`}
              initial={reduceMotion ? false : { opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: item.delay, duration: 0.6 }}
            >
              <Icon className="size-3 text-signal" aria-hidden="true" />
              {item.label}
            </motion.span>
          );
        })}

        <motion.div
          className="absolute inset-x-4 bottom-4 flex items-center justify-between gap-3 rounded-xl border border-line bg-ink/80 px-4 py-3 backdrop-blur-xl"
          initial={reduceMotion ? false : { opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.7, duration: 0.7 }}
        >
          <div>
            <p className="font-mono text-[0.5rem] uppercase tracking-[0.18em] text-muted">
              Currently
            </p>
            <p className="mt-0.5 text-xs font-medium text-paper">
              AI Engineer · {site.company}
            </p>
          </div>
          <a
            href={site.githubUrl}
            target="_blank"
            rel="noreferrer noopener"
            className="grid size-8 shrink-0 place-items-center rounded-full border border-line text-paper-dim transition-colors hover:border-signal/40 hover:text-signal"
            aria-label="Open GitHub profile"
          >
            <ArrowUpRight className="size-3.5" aria-hidden="true" />
          </a>
        </motion.div>
      </div>

      <div
        className="absolute -right-3 top-[12%] size-2 rounded-full bg-signal shadow-[0_0_18px_rgba(217,255,99,0.8)]"
        aria-hidden="true"
      />
      <div
        className="absolute -left-2 bottom-[18%] size-1.5 rounded-full bg-electric shadow-[0_0_16px_rgba(159,180,255,0.8)]"
        aria-hidden="true"
      />
    </div>
  );
}
