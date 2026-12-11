"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { Command, Menu, Sparkles, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { navigation, site } from "@/lib/site";
import { cn } from "@/lib/utils";

export function SiteHeader() {
  const pathname = usePathname();
  const [scrolled, setScrolled] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const reduceMotion = useReducedMotion();
  const closeButtonRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 24);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  useEffect(() => {
    if (!menuOpen) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setMenuOpen(false);
    };
    document.addEventListener("keydown", onKeyDown);
    document.body.style.overflow = "hidden";
    closeButtonRef.current?.focus();

    return () => {
      document.removeEventListener("keydown", onKeyDown);
      document.body.style.overflow = "";
    };
  }, [menuOpen]);

  const openPalette = () => {
    window.dispatchEvent(new Event("open-command-palette"));
  };

  return (
    <>
      <header
        className={cn(
          "fixed inset-x-0 top-0 z-50 transition-all duration-500",
          scrolled
            ? "border-b border-line bg-ink/80 py-2.5 backdrop-blur-xl"
            : "border-b border-transparent py-4",
        )}
      >
        <div className="container-shell flex items-center justify-between gap-4">
          <Link
            href="/"
            className="group flex items-center gap-3"
            aria-label={`${site.name} — home`}
          >
            <span className="relative grid size-9 place-items-center rounded-full border border-line-strong bg-ink-soft font-mono text-[0.625rem] font-semibold tracking-[0.08em] text-signal transition-colors duration-300 group-hover:border-signal/50">
              {site.initials}
              <span className="absolute -right-0.5 -top-0.5 size-1.5 rounded-full bg-signal shadow-[0_0_12px_rgba(217,255,99,0.8)]" />
            </span>
            <span className="hidden leading-tight sm:block">
              <span className="block text-[0.8125rem] font-semibold tracking-[-0.02em] text-paper">
                {site.name}
              </span>
              <span className="block font-mono text-[0.5625rem] uppercase tracking-[0.18em] text-muted">
                {site.role}
              </span>
            </span>
          </Link>

          <nav
            className="hidden items-center gap-1 rounded-full border border-line bg-white/[0.025] p-1 lg:flex"
            aria-label="Primary navigation"
          >
            {navigation.map((item) => {
              const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  aria-current={active ? "page" : undefined}
                  className={cn(
                    "relative rounded-full px-3.5 py-2 text-[0.75rem] font-medium transition-colors duration-300",
                    active
                      ? "text-ink"
                      : "text-paper-dim hover:text-paper",
                  )}
                >
                  {active ? (
                    <motion.span
                      layoutId="nav-pill"
                      className="absolute inset-0 rounded-full bg-signal"
                      transition={{
                        type: "spring",
                        stiffness: 380,
                        damping: 32,
                      }}
                    />
                  ) : null}
                  <span className="relative z-10">{item.label}</span>
                </Link>
              );
            })}
          </nav>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={openPalette}
              className="hidden h-9 items-center gap-2 rounded-full border border-line px-3 font-mono text-[0.625rem] uppercase tracking-[0.12em] text-muted transition-colors hover:border-line-strong hover:text-paper md:flex"
              aria-label="Open command palette"
            >
              <Command className="size-3" aria-hidden="true" />
              <span>Menu</span>
              <kbd className="rounded border border-line bg-white/[0.04] px-1.5 py-0.5 text-[0.5625rem] text-paper-dim">
                K
              </kbd>
            </button>

            <Link
              href="/assistant"
              className="group hidden h-9 items-center gap-2 rounded-full border border-signal/30 bg-signal/[0.07] px-3.5 font-mono text-[0.625rem] uppercase tracking-[0.12em] text-signal transition-all hover:border-signal/60 hover:bg-signal/[0.12] sm:flex"
            >
              <Sparkles
                className="size-3 transition-transform duration-300 group-hover:rotate-12"
                aria-hidden="true"
              />
              Ask AI
            </Link>

            <button
              type="button"
              onClick={() => setMenuOpen(true)}
              className="grid size-9 place-items-center rounded-full border border-line text-paper transition-colors hover:border-line-strong lg:hidden"
              aria-label="Open navigation menu"
              aria-expanded={menuOpen}
            >
              <Menu className="size-4" aria-hidden="true" />
            </button>
          </div>
        </div>
      </header>

      <AnimatePresence>
        {menuOpen ? (
          <motion.div
            className="fixed inset-0 z-[60] flex flex-col bg-ink/97 backdrop-blur-xl lg:hidden"
            initial={reduceMotion ? false : { opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={reduceMotion ? { opacity: 1 } : { opacity: 0 }}
            transition={{ duration: 0.25 }}
            role="dialog"
            aria-modal="true"
            aria-label="Navigation menu"
          >
            <div className="container-shell flex items-center justify-between py-4">
              <span className="font-mono text-[0.625rem] uppercase tracking-[0.2em] text-muted">
                Navigation
              </span>
              <button
                ref={closeButtonRef}
                type="button"
                onClick={() => setMenuOpen(false)}
                className="grid size-10 place-items-center rounded-full border border-line text-paper"
                aria-label="Close navigation menu"
              >
                <X className="size-4" aria-hidden="true" />
              </button>
            </div>

            <nav
              className="container-shell flex flex-1 flex-col justify-center gap-1"
              aria-label="Mobile navigation"
            >
              {navigation.map((item, index) => (
                <motion.div
                  key={item.href}
                  initial={
                    reduceMotion ? false : { opacity: 0, y: 24 }
                  }
                  animate={{ opacity: 1, y: 0 }}
                  transition={{
                    delay: 0.06 + index * 0.05,
                    duration: 0.45,
                    ease: [0.16, 1, 0.3, 1],
                  }}
                >
                  <Link
                    href={item.href}
                    onClick={() => setMenuOpen(false)}
                    className="group flex items-baseline justify-between border-b border-line py-4"
                  >
                    <span className="display text-4xl text-paper transition-colors group-hover:text-signal">
                      {item.label}
                    </span>
                    <span className="font-mono text-[0.625rem] text-muted">
                      0{index + 1}
                    </span>
                  </Link>
                </motion.div>
              ))}
              <motion.div
                initial={reduceMotion ? false : { opacity: 0, y: 24 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: 0.38, duration: 0.45 }}
                className="mt-8 flex flex-col gap-3"
              >
                <Link
                  href="/assistant"
                  onClick={() => setMenuOpen(false)}
                  className="flex h-12 items-center justify-center gap-2 rounded-full bg-signal font-mono text-xs uppercase tracking-[0.12em] text-ink"
                >
                  <Sparkles className="size-4" aria-hidden="true" />
                  Ask the portfolio assistant
                </Link>
                <a
                  href={site.githubUrl}
                  target="_blank"
                  rel="noreferrer noopener"
                  className="flex h-12 items-center justify-center rounded-full border border-line-strong font-mono text-xs uppercase tracking-[0.12em] text-paper"
                >
                  GitHub
                </a>
              </motion.div>
            </nav>

            <div className="container-shell border-t border-line py-5 font-mono text-[0.625rem] uppercase tracking-[0.14em] text-muted">
              {site.location}
            </div>
          </motion.div>
        ) : null}
      </AnimatePresence>
    </>
  );
}
