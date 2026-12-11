"use client";

import { useEffect, useRef } from "react";
import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { ArrowDown } from "lucide-react";
import type { ArchitectureStep } from "@/lib/site";

export function ArchitectureMap({
  steps,
  accent,
}: {
  steps: readonly ArchitectureStep[];
  accent: string;
}) {
  const rootRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const root = rootRef.current;
    if (!root) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

    gsap.registerPlugin(ScrollTrigger);
    const context = gsap.context(() => {
      const nodes = gsap.utils.toArray<HTMLElement>("[data-arch-node]");
      gsap.fromTo(
        nodes,
        { opacity: 0, y: 22 },
        {
          opacity: 1,
          y: 0,
          duration: 0.65,
          stagger: 0.12,
          ease: "power3.out",
          scrollTrigger: {
            trigger: root,
            start: "top 82%",
            once: true,
          },
        },
      );

      const line = root.querySelector<HTMLElement>("[data-arch-line]");
      if (line) {
        gsap.fromTo(
          line,
          { scaleX: 0 },
          {
            scaleX: 1,
            duration: 1.3,
            ease: "power2.inOut",
            scrollTrigger: {
              trigger: root,
              start: "top 82%",
              once: true,
            },
          },
        );
      }
    }, root);

    return () => context.revert();
  }, []);

  return (
    <div ref={rootRef} className="relative">
      <div
        className="absolute left-0 right-0 top-10 hidden h-px origin-left bg-line lg:block"
        data-arch-line
        aria-hidden="true"
      />
      <ol className="grid gap-3 lg:grid-cols-4">
        {steps.map((step, index) => (
          <li
            key={step.label}
            data-arch-node
            className="group relative rounded-xl border border-line bg-ink p-5 transition-colors duration-300 hover:border-line-strong hover:bg-ink-card"
          >
            <div className="flex items-center justify-between">
              <span
                className="grid size-9 place-items-center rounded-full border font-mono text-[0.5625rem]"
                style={{
                  borderColor: `${accent}55`,
                  backgroundColor: `${accent}12`,
                  color: accent,
                }}
              >
                {step.label}
              </span>
              {index < steps.length - 1 ? (
                <ArrowDown
                  className="size-3.5 text-muted lg:-rotate-90"
                  aria-hidden="true"
                />
              ) : (
                <span
                  className="size-1.5 rounded-full"
                  style={{ backgroundColor: accent }}
                  aria-hidden="true"
                />
              )}
            </div>
            <h4 className="mt-5 text-sm font-semibold tracking-[-0.01em] text-paper">
              {step.title}
            </h4>
            <p className="mt-2 text-xs leading-6 text-muted">{step.detail}</p>
          </li>
        ))}
      </ol>
    </div>
  );
}
