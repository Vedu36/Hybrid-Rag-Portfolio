"use client";

import { useRouter } from "next/navigation";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import {
  ArrowUpRight,
  Download,
  FileText,
  FolderGit2,
  Home,
  Layers,
  Search,
  Sparkles,
  User,
  Wrench,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { navigation, projects, site } from "@/lib/site";
import { cn } from "@/lib/utils";

interface PaletteItem {
  id: string;
  label: string;
  description: string;
  href: string;
  external?: boolean;
  icon: React.ComponentType<{ className?: string }>;
  section: string;
}

const icons = {
  "/": Home,
  "/about": User,
  "/experience": FolderGit2,
  "/skills": Wrench,
  "/projects": Layers,
  "/resume": FileText,
  "/assistant": Sparkles,
} as const;

const baseItems: PaletteItem[] = [
  ...navigation.map((item) => ({
    id: item.href,
    label: item.label,
    description:
      item.href === "/about"
        ? "Background, principles, and how I work"
        : item.href === "/experience"
          ? "Roles and current focus"
          : item.href === "/skills"
            ? "Capabilities across AI and engineering"
            : item.href === "/projects"
              ? "Case studies and live GitHub work"
              : "Read or download the resume",
    href: item.href,
    icon: icons[item.href as keyof typeof icons],
    section: "Pages",
  })),
  {
    id: "assistant",
    label: "Portfolio assistant",
    description: "Ask about projects, skills, or experience",
    href: "/assistant",
    icon: Sparkles,
    section: "Pages",
  },
  ...projects.map((project) => ({
    id: project.slug,
    label: project.title,
    description: project.kicker,
    href: `/projects/${project.slug}`,
    icon: Layers,
    section: "Case studies",
  })),
  {
    id: "github",
    label: "GitHub profile",
    description: `Open github.com/${site.githubUsername}`,
    href: site.githubUrl,
    external: true,
    icon: FolderGit2,
    section: "Elsewhere",
  },
  {
    id: "resume",
    label: "Download resume",
    description: "Generated PDF from the current portfolio content",
    href: "/api/resume",
    external: true,
    icon: Download,
    section: "Actions",
  },
];

export function CommandPalette() {
  const router = useRouter();
  const reduceMotion = useReducedMotion();
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [activeIndex, setActiveIndex] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);
  const restoreFocusRef = useRef<HTMLElement | null>(null);

  const items = useMemo(() => {
    const normalized = query.trim().toLowerCase();
    if (!normalized) return baseItems;
    return baseItems.filter((item) =>
      `${item.label} ${item.description} ${item.section}`
        .toLowerCase()
        .includes(normalized),
    );
  }, [query]);

  useEffect(() => {
    const openPalette = () => {
      restoreFocusRef.current = document.activeElement as HTMLElement | null;
      setQuery("");
      setActiveIndex(0);
      setOpen(true);
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (
        (event.metaKey || event.ctrlKey) &&
        event.key.toLowerCase() === "k"
      ) {
        event.preventDefault();
        setOpen((current) => {
          if (current) return false;
          restoreFocusRef.current =
            document.activeElement as HTMLElement | null;
          return true;
        });
        setQuery("");
        setActiveIndex(0);
      }

      if (event.key === "Escape") {
        setOpen(false);
      }
    };

    window.addEventListener("open-command-palette", openPalette);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("open-command-palette", openPalette);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, []);

  useEffect(() => {
    if (!open) {
      document.body.style.overflow = "";
      restoreFocusRef.current?.focus();
      return;
    }

    document.body.style.overflow = "hidden";
    const frame = requestAnimationFrame(() => inputRef.current?.focus());
    return () => {
      cancelAnimationFrame(frame);
      document.body.style.overflow = "";
    };
  }, [open]);

  const safeActiveIndex =
    items.length === 0 ? 0 : Math.min(activeIndex, items.length - 1);

  const runItem = (item: PaletteItem) => {
    setOpen(false);
    setQuery("");
    if (item.external) {
      window.open(item.href, "_blank", "noopener,noreferrer");
      return;
    }
    router.push(item.href);
  };

  const onInputKeyDown = (event: React.KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setActiveIndex(
        items.length === 0 ? 0 : (safeActiveIndex + 1) % items.length,
      );
    }
    if (event.key === "ArrowUp") {
      event.preventDefault();
      setActiveIndex(
        items.length === 0
          ? 0
          : (safeActiveIndex - 1 + items.length) % items.length,
      );
    }
    if (event.key === "Enter") {
      event.preventDefault();
      const item = items[safeActiveIndex];
      if (item) runItem(item);
    }
  };

  let lastSection = "";

  return (
    <AnimatePresence>
      {open ? (
        <motion.div
          className="fixed inset-0 z-[90] flex items-start justify-center bg-ink/75 px-4 pt-[12vh] backdrop-blur-md"
          initial={reduceMotion ? false : { opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={reduceMotion ? { opacity: 1 } : { opacity: 0 }}
          transition={{ duration: 0.2 }}
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) setOpen(false);
          }}
        >
          <motion.div
            role="dialog"
            aria-modal="true"
            aria-label="Command palette"
            className="w-full max-w-2xl overflow-hidden rounded-2xl border border-line-strong bg-ink-soft shadow-2xl shadow-black/60"
            initial={
              reduceMotion ? false : { opacity: 0, y: -12, scale: 0.985 }
            }
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={reduceMotion ? { opacity: 1 } : { opacity: 0, y: -8 }}
            transition={{ duration: 0.25, ease: [0.16, 1, 0.3, 1] }}
          >
            <div className="flex items-center gap-3 border-b border-line px-4">
              <Search
                className="size-4 shrink-0 text-muted"
                aria-hidden="true"
              />
              <input
                ref={inputRef}
                value={query}
                onChange={(event) => {
                  setQuery(event.target.value);
                  setActiveIndex(0);
                }}
                onKeyDown={onInputKeyDown}
                placeholder="Search pages, projects, actions..."
                className="h-14 w-full bg-transparent text-sm text-paper outline-none placeholder:text-muted/70"
                aria-label="Search commands"
                aria-controls="command-results"
                aria-activedescendant={
                  items[safeActiveIndex]
                    ? `command-${items[safeActiveIndex].id}`
                    : undefined
                }
                autoComplete="off"
                spellCheck={false}
              />
              <kbd className="hidden shrink-0 rounded border border-line bg-white/[0.04] px-1.5 py-0.5 font-mono text-[0.5625rem] text-muted sm:block">
                ESC
              </kbd>
            </div>

            <div
              id="command-results"
              className="max-h-[min(60vh,28rem)] overflow-y-auto p-2"
              role="listbox"
              aria-label="Commands"
            >
              {items.length === 0 ? (
                <p className="px-4 py-10 text-center text-sm text-muted">
                  No results for “{query}”. Try “RAG”, “resume”, or “GitHub”.
                </p>
              ) : (
                items.map((item, index) => {
                  const showSection = item.section !== lastSection;
                  lastSection = item.section;
                  const Icon = item.icon;
                  return (
                    <div key={item.id}>
                      {showSection ? (
                        <p className="px-3 pb-1.5 pt-4 font-mono text-[0.5625rem] uppercase tracking-[0.18em] text-muted/70">
                          {item.section}
                        </p>
                      ) : null}
                      <button
                        type="button"
                        id={`command-${item.id}`}
                        role="option"
                        aria-selected={index === safeActiveIndex}
                        onMouseEnter={() => setActiveIndex(index)}
                        onClick={() => runItem(item)}
                        className={cn(
                          "flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-left transition-colors",
                          index === safeActiveIndex
                            ? "bg-white/[0.07]"
                            : "hover:bg-white/[0.04]",
                        )}
                      >
                        <span
                          className={cn(
                            "grid size-8 shrink-0 place-items-center rounded-lg border",
                            index === safeActiveIndex
                              ? "border-signal/40 bg-signal/10 text-signal"
                              : "border-line bg-white/[0.025] text-muted",
                          )}
                        >
                          <Icon className="size-3.5" />
                        </span>
                        <span className="min-w-0 flex-1">
                          <span className="block truncate text-[0.8125rem] font-medium text-paper">
                            {item.label}
                          </span>
                          <span className="block truncate text-[0.6875rem] text-muted">
                            {item.description}
                          </span>
                        </span>
                        <ArrowUpRight
                          className={cn(
                            "size-3.5 shrink-0 transition-opacity",
                            index === safeActiveIndex
                              ? "text-paper-dim opacity-100"
                              : "opacity-0",
                          )}
                          aria-hidden="true"
                        />
                      </button>
                    </div>
                  );
                })
              )}
            </div>

            <div className="flex items-center justify-between border-t border-line px-4 py-2.5 font-mono text-[0.5625rem] uppercase tracking-[0.12em] text-muted">
              <span>↑↓ navigate · ↵ open</span>
              <span className="hidden sm:block">Portfolio / command</span>
            </div>
          </motion.div>
        </motion.div>
      ) : null}
    </AnimatePresence>
  );
}
