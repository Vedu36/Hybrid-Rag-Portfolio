"use client";

import { useEffect } from "react";
import { RotateCcw, TriangleAlert } from "lucide-react";

export default function ErrorBoundary({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    console.error(error);
  }, [error]);

  return (
    <main className="relative flex min-h-dvh flex-col items-center justify-center overflow-hidden px-5 py-20 text-center">
      <div
        className="pointer-events-none absolute left-1/2 top-1/3 size-[32rem] -translate-x-1/2 rounded-full opacity-25 blur-3xl"
        style={{
          background:
            "radial-gradient(circle, rgba(255,120,90,0.22), transparent 68%)",
        }}
        aria-hidden="true"
      />

      <div className="relative">
        <span className="mx-auto grid size-12 place-items-center rounded-2xl border border-ember/30 bg-ember/[0.06] text-ember">
          <TriangleAlert className="size-5" aria-hidden="true" />
        </span>
        <p className="mt-6 font-mono text-[0.5625rem] uppercase tracking-[0.2em] text-muted">
          Runtime error
        </p>
        <h1 className="display mt-4 text-[clamp(2.8rem,8vw,5.5rem)] text-paper">
          Something broke{" "}
          <span className="italic text-ember">visibly.</span>
        </h1>
        <p className="mx-auto mt-5 max-w-md text-sm leading-7 text-muted">
          The page failed to render. No error details are hidden from you, and
          nothing sensitive is shown here.
        </p>
        {error.digest ? (
          <p className="mt-3 font-mono text-[0.5625rem] uppercase tracking-[0.12em] text-muted">
            Digest {error.digest}
          </p>
        ) : null}

        <button
          type="button"
          onClick={reset}
          className="mt-8 inline-flex h-11 items-center justify-center gap-2 rounded-full bg-signal px-5 font-mono text-[0.625rem] font-semibold uppercase tracking-[0.12em] text-ink transition-colors hover:bg-[#e5ff8f]"
        >
          <RotateCcw className="size-3.5" aria-hidden="true" />
          Try again
        </button>
      </div>
    </main>
  );
}
