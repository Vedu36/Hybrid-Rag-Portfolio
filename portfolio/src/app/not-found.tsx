import type { Metadata } from "next";
import Link from "next/link";
import { ArrowLeft, Compass } from "lucide-react";
import { navigation, site } from "@/lib/site";

export const metadata: Metadata = {
  title: "Page not found",
  robots: { index: false, follow: false },
};

export default function NotFound() {
  return (
    <main className="relative flex min-h-dvh flex-col items-center justify-center overflow-hidden px-5 py-20 text-center">
      <div
        className="pointer-events-none absolute inset-0 opacity-[0.16]"
        style={{
          backgroundImage:
            "linear-gradient(rgba(242,242,233,0.08) 1px, transparent 1px), linear-gradient(90deg, rgba(242,242,233,0.08) 1px, transparent 1px)",
          backgroundSize: "72px 72px",
          maskImage:
            "radial-gradient(circle at 50% 45%, black, transparent 70%)",
        }}
        aria-hidden="true"
      />
      <div
        className="pointer-events-none absolute left-1/2 top-1/3 size-[34rem] -translate-x-1/2 rounded-full opacity-30 blur-3xl"
        style={{
          background:
            "radial-gradient(circle, rgba(217,255,99,0.16), transparent 68%)",
        }}
        aria-hidden="true"
      />

      <div className="relative">
        <span className="mx-auto grid size-12 place-items-center rounded-2xl border border-signal/25 bg-signal/[0.06] text-signal">
          <Compass className="size-5" aria-hidden="true" />
        </span>
        <p className="mt-6 font-mono text-[0.5625rem] uppercase tracking-[0.2em] text-muted">
          404 / {site.name}
        </p>
        <h1 className="display mt-4 text-[clamp(3rem,9vw,6.5rem)] text-paper">
          Lost the{" "}
          <span className="italic text-signal">thread.</span>
        </h1>
        <p className="mx-auto mt-5 max-w-md text-sm leading-7 text-muted">
          This route does not exist. The work, the case studies, and the
          assistant are still where they should be.
        </p>

        <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
          <Link
            href="/"
            className="inline-flex h-11 items-center justify-center gap-2 rounded-full bg-signal px-5 font-mono text-[0.625rem] font-semibold uppercase tracking-[0.12em] text-ink transition-colors hover:bg-[#e5ff8f]"
          >
            <ArrowLeft className="size-3.5" aria-hidden="true" />
            Back home
          </Link>
          <Link
            href="/projects"
            className="inline-flex h-11 items-center justify-center rounded-full border border-line-strong bg-white/[0.035] px-5 font-mono text-[0.625rem] uppercase tracking-[0.12em] text-paper transition-colors hover:border-paper/30 hover:bg-white/[0.06]"
          >
            Browse projects
          </Link>
        </div>

        <nav
          className="mt-10 flex flex-wrap items-center justify-center gap-x-5 gap-y-2"
          aria-label="Site sections"
        >
          {navigation.map((item) => (
            <Link
              key={item.href}
              href={item.href}
              className="font-mono text-[0.5625rem] uppercase tracking-[0.12em] text-muted transition-colors hover:text-paper"
            >
              {item.label}
            </Link>
          ))}
        </nav>
      </div>
    </main>
  );
}
