"use client";

import { Printer } from "lucide-react";

export function PrintButton() {
  return (
    <button
      type="button"
      onClick={() => window.print()}
      className="group inline-flex h-12 shrink-0 items-center justify-center gap-2 rounded-full border border-line-strong bg-white/[0.035] px-6 font-mono text-xs font-medium uppercase tracking-[0.1em] text-paper transition-all duration-300 hover:border-paper/30 hover:bg-white/[0.06]"
    >
      <Printer
        className="size-3.5 transition-transform group-hover:-translate-y-0.5"
        aria-hidden="true"
      />
      Print
    </button>
  );
}
