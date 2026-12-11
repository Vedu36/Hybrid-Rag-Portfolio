import Link from "next/link";
import { ArrowUpRight, LockKeyhole } from "lucide-react";
import { navigation, site } from "@/lib/site";
import { Github } from "@/components/ui/icons";
import { ActionLink } from "@/components/ui/action-link";

export function SiteFooter() {
  const year = new Date().getUTCFullYear();
  const contactHref = site.email
    ? `mailto:${site.email}`
    : site.githubUrl;
  const contactLabel = site.email ? "Email me" : "Message on GitHub";

  return (
    <footer className="relative mt-10 overflow-hidden border-t border-line">
      <div
        className="pointer-events-none absolute -right-40 top-0 size-[34rem] rounded-full opacity-40 blur-3xl"
        style={{
          background:
            "radial-gradient(circle, rgba(217,255,99,0.18), transparent 65%)",
        }}
        aria-hidden="true"
      />

      <div className="container-shell relative">
        <div className="grid gap-12 py-20 md:py-28 lg:grid-cols-[1.1fr_0.9fr] lg:items-end">
          <div>
            <p className="eyebrow">Next conversation</p>
            <h2 className="display mt-6 max-w-3xl text-[clamp(3rem,7.5vw,7rem)] text-paper">
              Have a hard AI problem{" "}
              <span className="italic text-signal">worth solving?</span>
            </h2>
            <p className="mt-7 max-w-xl text-pretty text-sm leading-7 text-muted md:text-base">
              I am interested in systems where reliability, clear boundaries,
              and thoughtful interfaces matter. Bring the ambiguous problem.
            </p>
            <div className="mt-9 flex flex-wrap items-center gap-3">
              <ActionLink
                href={contactHref}
                external
                size="lg"
              >
                {contactLabel}
              </ActionLink>
              <ActionLink
                href={site.githubUrl}
                variant="secondary"
                external
                size="lg"
                arrow={false}
              >
                <Github className="size-4" aria-hidden="true" />
                GitHub
              </ActionLink>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-8 lg:justify-items-end">
            <div>
              <p className="font-mono text-[0.625rem] uppercase tracking-[0.18em] text-muted">
                Explore
              </p>
              <ul className="mt-4 space-y-2.5">
                {navigation.map((item) => (
                  <li key={item.href}>
                    <Link
                      href={item.href}
                      className="text-sm text-paper-dim transition-colors hover:text-signal"
                    >
                      {item.label}
                    </Link>
                  </li>
                ))}
                <li>
                  <Link
                    href="/assistant"
                    className="text-sm text-paper-dim transition-colors hover:text-signal"
                  >
                    AI assistant
                  </Link>
                </li>
              </ul>
            </div>

            <div>
              <p className="font-mono text-[0.625rem] uppercase tracking-[0.18em] text-muted">
                Elsewhere
              </p>
              <ul className="mt-4 space-y-2.5">
                <li>
                  <a
                    href={site.githubUrl}
                    target="_blank"
                    rel="noreferrer noopener"
                    className="group inline-flex items-center gap-1.5 text-sm text-paper-dim transition-colors hover:text-signal"
                  >
                    GitHub
                    <ArrowUpRight
                      className="size-3 transition-transform group-hover:-translate-y-0.5 group-hover:translate-x-0.5"
                      aria-hidden="true"
                    />
                  </a>
                </li>
                {site.linkedinUrl ? (
                  <li>
                    <a
                      href={site.linkedinUrl}
                      target="_blank"
                      rel="noreferrer noopener"
                      className="inline-flex items-center gap-1.5 text-sm text-paper-dim transition-colors hover:text-signal"
                    >
                      LinkedIn
                    </a>
                  </li>
                ) : null}
                {site.xUrl ? (
                  <li>
                    <a
                      href={site.xUrl}
                      target="_blank"
                      rel="noreferrer noopener"
                      className="inline-flex items-center gap-1.5 text-sm text-paper-dim transition-colors hover:text-signal"
                    >
                      X / Twitter
                    </a>
                  </li>
                ) : null}
                {site.email ? (
                  <li>
                    <a
                      href={`mailto:${site.email}`}
                      className="text-sm text-paper-dim transition-colors hover:text-signal"
                    >
                      Email
                    </a>
                  </li>
                ) : null}
                <li>
                  <Link
                    href="/admin/login"
                    className="inline-flex items-center gap-1.5 text-sm text-paper-dim transition-colors hover:text-signal"
                  >
                    <LockKeyhole className="size-3" aria-hidden="true" />
                    Operations
                  </Link>
                </li>
              </ul>
            </div>
          </div>
        </div>

        <div className="flex flex-col gap-4 border-t border-line py-6 text-[0.6875rem] text-muted sm:flex-row sm:items-center sm:justify-between">
          <p>
            © {year} {site.name}. Designed and built with intent.
          </p>
          <div className="flex flex-wrap items-center gap-5">
            <span className="inline-flex items-center gap-2">
              <span className="signal-dot" aria-hidden="true" />
              {site.availability}
            </span>
            <a
              href="#top"
              className="font-mono uppercase tracking-[0.14em] transition-colors hover:text-paper"
            >
              Back to top ↑
            </a>
          </div>
        </div>
      </div>
    </footer>
  );
}
