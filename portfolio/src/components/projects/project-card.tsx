"use client";

import Link from "next/link";
import { motion, useMotionValue, useReducedMotion, useSpring } from "motion/react";
import { ArrowUpRight } from "lucide-react";
import { useRef } from "react";
import type { Project } from "@/lib/site";
import { cn } from "@/lib/utils";
import { ProjectArtwork } from "@/components/ui/project-artwork";

export function ProjectCard({
  project,
  className,
  index,
}: {
  project: Project;
  className?: string;
  index?: number;
}) {
  const reduceMotion = useReducedMotion();
  const ref = useRef<HTMLDivElement>(null);
  const rotateX = useMotionValue(0);
  const rotateY = useMotionValue(0);
  const springX = useSpring(rotateX, { stiffness: 220, damping: 24 });
  const springY = useSpring(rotateY, { stiffness: 220, damping: 24 });

  const onPointerMove = (event: React.PointerEvent<HTMLDivElement>) => {
    if (reduceMotion || event.pointerType === "touch") return;
    const rect = ref.current?.getBoundingClientRect();
    if (!rect) return;
    const x = (event.clientX - rect.left) / rect.width - 0.5;
    const y = (event.clientY - rect.top) / rect.height - 0.5;
    rotateY.set(x * 3.6);
    rotateX.set(y * -3.6);
    ref.current?.style.setProperty("--spot-x", `${(x + 0.5) * 100}%`);
    ref.current?.style.setProperty("--spot-y", `${(y + 0.5) * 100}%`);
  };

  const reset = () => {
    rotateX.set(0);
    rotateY.set(0);
  };

  return (
    <motion.div
      ref={ref}
      onPointerMove={onPointerMove}
      onPointerLeave={reset}
      style={
        reduceMotion
          ? undefined
          : {
              rotateX: springX,
              rotateY: springY,
              transformPerspective: 1200,
            }
      }
      className={cn("group relative h-full will-change-transform", className)}
    >
      <Link
        href={`/projects/${project.slug}`}
        className="relative flex h-full flex-col overflow-hidden rounded-2xl border border-line bg-ink-card/60 transition-colors duration-500 hover:border-line-strong"
        aria-label={`Read the ${project.title} case study`}
      >
        <div
          className="pointer-events-none absolute inset-0 z-20 opacity-0 transition-opacity duration-500 group-hover:opacity-100"
          style={{
            background:
              "radial-gradient(220px circle at var(--spot-x, 50%) var(--spot-y, 50%), rgba(217,255,99,0.08), transparent 70%)",
          }}
          aria-hidden="true"
        />

        <div className="relative overflow-hidden">
          <ProjectArtwork
            project={project}
            className="aspect-[16/10] transition-transform duration-700 ease-out group-hover:scale-[1.025]"
          />
          {typeof index === "number" ? (
            <span className="absolute bottom-4 left-5 font-mono text-[0.625rem] text-white/40">
              {String(index + 1).padStart(2, "0")}
            </span>
          ) : null}
        </div>

        <div className="flex flex-1 flex-col p-5 md:p-6">
          <div className="flex items-center justify-between gap-4">
            <span className="font-mono text-[0.5625rem] uppercase tracking-[0.16em] text-signal/80">
              {project.kicker}
            </span>
            <ArrowUpRight
              className="size-4 text-muted transition-all duration-300 group-hover:-translate-y-0.5 group-hover:translate-x-0.5 group-hover:text-signal"
              aria-hidden="true"
            />
          </div>

          <h3 className="mt-4 text-xl font-semibold tracking-[-0.025em] text-paper md:text-2xl">
            {project.title}
          </h3>
          <p className="mt-3 line-clamp-2 text-sm leading-6 text-muted">
            {project.summary}
          </p>

          <div className="mt-auto flex items-center justify-between gap-4 pt-6">
            <div className="flex flex-wrap gap-1.5">
              {project.stack.slice(0, 3).map((item) => (
                <span
                  key={item}
                  className="rounded-full border border-line px-2 py-1 font-mono text-[0.5rem] uppercase tracking-[0.1em] text-paper-dim"
                >
                  {item}
                </span>
              ))}
            </div>
            <span className="shrink-0 font-mono text-[0.5625rem] uppercase tracking-[0.12em] text-muted transition-colors group-hover:text-paper">
              Case study
            </span>
          </div>
        </div>
      </Link>
    </motion.div>
  );
}
