"use client";

import { motion, useReducedMotion } from "motion/react";

const lines = [
  { text: "I build AI systems", className: "" },
  { text: "that survive", className: "" },
  { text: "contact with reality.", className: "italic text-signal" },
];

export function HeroHeadline() {
  const reduceMotion = useReducedMotion();
  const label =
    "I build AI systems that survive contact with reality.";

  return (
    <h1
      aria-label={label}
      className="display mt-7 text-[clamp(3rem,7.6vw,7.2rem)] text-paper"
    >
      {lines.map((line, index) => (
        <motion.span
          key={line.text}
          className={`block ${line.className}`}
          aria-hidden="true"
          initial={
            reduceMotion ? false : { opacity: 0, y: 46, filter: "blur(10px)" }
          }
          animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
          transition={{
            delay: 0.12 + index * 0.12,
            duration: 0.9,
            ease: [0.16, 1, 0.3, 1],
          }}
        >
          {line.text}
        </motion.span>
      ))}
    </h1>
  );
}
