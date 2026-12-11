import type { Metadata } from "next";
import Link from "next/link";
import { ArrowUpRight, Download, FileText } from "lucide-react";
import { experience, projects, site, skillGroups } from "@/lib/site";

export const metadata: Metadata = {
  title: "Content",
  robots: { index: false, follow: false },
};

const routes = [
  "/",
  "/about",
  "/experience",
  "/skills",
  "/projects",
  ...projects.map((project) => `/projects/${project.slug}`),
  "/resume",
  "/assistant",
  "/api/resume",
  "/api/chat",
  "/admin",
];

export default function AdminContentPage() {
  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <p className="font-mono text-[0.5625rem] uppercase tracking-[0.16em] text-signal/80">
            Content
          </p>
          <h1 className="mt-3 text-3xl font-semibold tracking-[-0.04em] text-paper md:text-4xl">
            Source of truth.
          </h1>
          <p className="mt-2 max-w-xl text-sm leading-6 text-muted">
            The portfolio is file-backed and type-checked. Editing content
            requires a deploy; this console provides inventory and export, not
            an unsafe runtime CMS.
          </p>
        </div>
        <a
          href="/api/admin/export"
          className="inline-flex h-9 shrink-0 items-center gap-2 rounded-lg border border-line px-3 font-mono text-[0.5625rem] uppercase tracking-[0.1em] text-paper-dim transition-colors hover:border-line-strong hover:text-paper"
        >
          <Download className="size-3.5" aria-hidden="true" />
          Export JSON
        </a>
      </div>

      <div className="grid gap-4 lg:grid-cols-[1.1fr_0.9fr]">
        <section className="rounded-xl border border-line bg-ink-card/50">
          <div className="flex items-center justify-between border-b border-line px-5 py-4">
            <h2 className="text-sm font-semibold text-paper">Projects</h2>
            <span className="font-mono text-[0.5rem] uppercase tracking-[0.1em] text-muted">
              {projects.length} entries
            </span>
          </div>
          <ul className="divide-y divide-line">
            {projects.map((project) => (
              <li key={project.slug} className="px-5 py-3.5">
                <div className="flex items-start justify-between gap-4">
                  <div className="min-w-0">
                    <Link
                      href={`/projects/${project.slug}`}
                      className="group inline-flex items-center gap-1.5 text-xs font-medium text-paper transition-colors hover:text-signal"
                    >
                      <span className="truncate">{project.title}</span>
                      <ArrowUpRight
                        className="size-3 shrink-0 opacity-0 transition-opacity group-hover:opacity-100"
                        aria-hidden="true"
                      />
                    </Link>
                    <p className="mt-1 truncate font-mono text-[0.5rem] uppercase tracking-[0.1em] text-muted">
                      {project.category} · {project.year} · {project.status}
                    </p>
                  </div>
                  <span className="shrink-0 font-mono text-[0.5rem] text-muted">
                    {project.featured ? "Featured" : "Archive"}
                  </span>
                </div>
              </li>
            ))}
          </ul>
        </section>

        <div className="space-y-4">
          <section className="rounded-xl border border-line bg-ink-card/50">
            <div className="border-b border-line px-5 py-4">
              <h2 className="text-sm font-semibold text-paper">Experience</h2>
            </div>
            <ul className="divide-y divide-line">
              {experience.map((role) => (
                <li key={`${role.company}-${role.role}`} className="px-5 py-3.5">
                  <p className="text-xs font-medium text-paper">{role.role}</p>
                  <p className="mt-0.5 text-[0.625rem] text-muted">
                    {role.company} · {role.period}
                  </p>
                </li>
              ))}
            </ul>
          </section>

          <section className="rounded-xl border border-line bg-ink-card/50">
            <div className="border-b border-line px-5 py-4">
              <h2 className="text-sm font-semibold text-paper">
                Skill groups
              </h2>
            </div>
            <ul className="divide-y divide-line">
              {skillGroups.map((group) => (
                <li
                  key={group.title}
                  className="flex items-center justify-between px-5 py-3"
                >
                  <span className="text-xs text-paper-dim">{group.title}</span>
                  <span className="font-mono text-[0.5rem] text-muted">
                    {group.items.length} items
                  </span>
                </li>
              ))}
            </ul>
          </section>

          <section className="rounded-xl border border-line bg-ink-card/50">
            <div className="border-b border-line px-5 py-4">
              <h2 className="text-sm font-semibold text-paper">Profile</h2>
            </div>
            <dl className="divide-y divide-line">
              {[
                ["Name", site.name],
                ["Role", `${site.role} · ${site.company}`],
                ["Location", site.location],
                ["Email", site.email ?? "Not configured"],
                ["GitHub", `@${site.githubUsername}`],
              ].map(([label, value]) => (
                <div
                  key={label}
                  className="flex items-center justify-between gap-4 px-5 py-2.5"
                >
                  <dt className="font-mono text-[0.5rem] uppercase tracking-[0.1em] text-muted">
                    {label}
                  </dt>
                  <dd className="truncate text-[0.6875rem] text-paper-dim">
                    {value}
                  </dd>
                </div>
              ))}
            </dl>
          </section>
        </div>
      </div>

      <section className="rounded-xl border border-line bg-ink-card/50">
        <div className="flex items-center justify-between border-b border-line px-5 py-4">
          <div className="flex items-center gap-2">
            <FileText className="size-4 text-signal/80" aria-hidden="true" />
            <h2 className="text-sm font-semibold text-paper">Published routes</h2>
          </div>
          <span className="font-mono text-[0.5rem] uppercase tracking-[0.1em] text-muted">
            {routes.length} routes
          </span>
        </div>
        <ul className="grid gap-px bg-line sm:grid-cols-2 lg:grid-cols-3">
          {routes.map((route) => (
            <li key={route} className="bg-ink px-4 py-2.5">
              <span className="font-mono text-[0.625rem] text-paper-dim">
                {route}
              </span>
            </li>
          ))}
        </ul>
      </section>

      <p className="rounded-xl border border-line bg-white/[0.015] px-5 py-4 text-xs leading-6 text-muted">
        Content lives in{" "}
        <code className="text-paper-dim">src/lib/site.ts</code>. The resume PDF
        and assistant prompt both read from the same source, so a content change
        propagates instead of drifting across three copies. This is deliberately
        not a public write interface: the deployment has no database or
        authenticated write path.
      </p>
    </div>
  );
}
