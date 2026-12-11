import { Asterisk } from "lucide-react";
import { focusAreas } from "@/lib/site";
import { cn } from "@/lib/utils";

export function SkillMarquee({ className }: { className?: string }) {
  const items = [...focusAreas, "Evaluation-first", "Local-first", "Product craft"];

  return (
    <div
      className={cn(
        "scroll-fade flex overflow-hidden border-y border-line py-4",
        className,
      )}
      aria-label="Areas of focus"
    >
      <div className="flex w-max animate-marquee items-center">
        {[0, 1].map((copy) => (
          <div
            key={copy}
            className="flex items-center"
            aria-hidden={copy === 1}
          >
            {items.map((item) => (
              <span
                key={`${copy}-${item}`}
                className="flex items-center gap-7 px-7 font-mono text-[0.625rem] uppercase tracking-[0.18em] text-paper-dim"
              >
                {item}
                <Asterisk
                  className="size-3 text-signal/70"
                  aria-hidden="true"
                />
              </span>
            ))}
          </div>
        ))}
      </div>
    </div>
  );
}
