import type { Metadata } from "next";
import Link from "next/link";
import {
  ArrowUpRight,
  Bot,
  Check,
  Database,
  LockKeyhole,
  Server,
  ShieldCheck,
  TriangleAlert,
} from "lucide-react";
import { getBackendStatus } from "@/lib/api/server";
import { getGitHubSnapshot } from "@/lib/github";
import { isAdminConfigured } from "@/lib/session";
import { experience, projects, site, skillGroups } from "@/lib/site";
import { OperationsPanel } from "@/components/admin/operations-panel";
import { Github } from "@/components/ui/icons";

export const metadata: Metadata = {
  title: "Operations overview",
  robots: { index: false, follow: false },
};

export default async function AdminPage() {
  const [github, aiStatus] = await Promise.all([
    getGitHubSnapshot(),
    getBackendStatus(),
  ]);

  const adminConfigured = isAdminConfigured();
  const deployment = process.env.VERCEL
    ? process.env.VERCEL_ENV ?? "Vercel"
    : process.env.NODE_ENV ?? "development";
  const region = process.env.VERCEL_REGION ?? "local";

  const checks = [
    {
      label: "Admin credentials configured",
      ok: adminConfigured,
      detail: "ADMIN_PASSWORD and a 32+ character AUTH_SECRET.",
    },
    {
      label: "AI backend reachable",
      ok: aiStatus.reachable ? aiStatus.contentLoaded : false,
      detail: aiStatus.reachable
        ? `${aiStatus.provider} / ${aiStatus.model} · content ${aiStatus.contentLoaded ? "loaded" : "missing"}`
        : `Start ${aiStatus.backendHost} or set AI_BACKEND_URL.`,
    },
    {
      label: "GitHub data available",
      ok: github.ok,
      detail: github.ok
        ? `${github.repos.length} repositories loaded from the API.`
        : github.error ?? "GitHub could not be reached.",
    },
    {
      label: "Server-only secrets",
      ok: true,
      detail: "Tokens and passwords are read from environment variables and never exposed in diagnostics.",
    },
    {
      label: "Assistant tool boundary",
      ok: true,
      detail: "The chat route has no filesystem, database, or command tools.",
    },
  ] as const;

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 md:flex-row md:items-end">
        <div>
          <p className="font-mono text-[0.5625rem] uppercase tracking-[0.16em] text-signal/80">
            Overview
          </p>
          <h1 className="mt-3 text-3xl font-semibold tracking-[-0.04em] text-paper md:text-4xl">
            Systems at a glance.
          </h1>
          <p className="mt-2 max-w-xl text-sm leading-6 text-muted">
            Live configuration, content inventory, and safe operational
            actions. Nothing here exposes a secret value.
          </p>
        </div>
        <Link
          href="/admin/integrations"
          className="inline-flex h-9 shrink-0 items-center gap-2 rounded-lg border border-line px-3 font-mono text-[0.5625rem] uppercase tracking-[0.1em] text-paper-dim transition-colors hover:border-line-strong hover:text-paper"
        >
          Integration detail
          <ArrowUpRight className="size-3" aria-hidden="true" />
        </Link>
      </div>

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {[
          {
            icon: Bot,
            label: "AI backend",
            value: aiStatus.reachable ? aiStatus.provider : "Offline",
            detail: aiStatus.reachable
              ? `${aiStatus.model} · ${aiStatus.isLocal ? "local" : "hosted"}`
              : aiStatus.backendHost,
          },
          {
            icon: Github,
            label: "GitHub",
            value: github.ok ? "Connected" : "Unavailable",
            detail: `@${site.githubUsername} · ${github.repos.length} repos cached`,
          },
          {
            icon: Server,
            label: "Deployment",
            value: deployment,
            detail: `Region ${region}`,
          },
          {
            icon: LockKeyhole,
            label: "Admin",
            value: adminConfigured ? "Protected" : "Not configured",
            detail: "Signed cookie session · 8h",
          },
        ].map((card) => {
          const Icon = card.icon;
          return (
            <div
              key={card.label}
              className="rounded-xl border border-line bg-ink-card/50 p-4"
            >
              <div className="flex items-center justify-between">
                <span className="font-mono text-[0.5rem] uppercase tracking-[0.14em] text-muted">
                  {card.label}
                </span>
                <Icon className="size-3.5 text-signal/70" aria-hidden="true" />
              </div>
              <p className="mt-3 text-lg font-semibold tracking-[-0.02em] text-paper">
                {card.value}
              </p>
              <p className="mt-0.5 text-[0.6875rem] text-muted">
                {card.detail}
              </p>
            </div>
          );
        })}
      </div>

      <OperationsPanel />

      <div className="grid gap-6 xl:grid-cols-[1.1fr_0.9fr]">
        <section className="rounded-xl border border-line bg-ink-card/50">
          <div className="border-b border-line px-5 py-4">
            <h2 className="text-sm font-semibold text-paper">
              Content inventory
            </h2>
          </div>
          <dl className="grid grid-cols-2 gap-px bg-line sm:grid-cols-4">
            {[
              { label: "Projects", value: projects.length },
              { label: "Experience", value: experience.length },
              { label: "Skill groups", value: skillGroups.length },
              {
                label: "Case studies",
                value: projects.filter((project) => project.featured).length,
              },
            ].map((item) => (
              <div key={item.label} className="bg-ink p-4">
                <dd className="text-2xl font-semibold tracking-[-0.03em] text-paper">
                  {item.value}
                </dd>
                <dt className="mt-1 font-mono text-[0.5rem] uppercase tracking-[0.12em] text-muted">
                  {item.label}
                </dt>
              </div>
            ))}
          </dl>
          <div className="border-t border-line p-5">
            <p className="font-mono text-[0.5rem] uppercase tracking-[0.14em] text-muted">
              Published case studies
            </p>
            <ul className="mt-3 space-y-2">
              {projects.slice(0, 4).map((project) => (
                <li
                  key={project.slug}
                  className="flex items-center justify-between gap-3 text-xs"
                >
                  <Link
                    href={`/projects/${project.slug}`}
                    className="truncate text-paper-dim transition-colors hover:text-signal"
                  >
                    {project.title}
                  </Link>
                  <span className="shrink-0 font-mono text-[0.5rem] uppercase tracking-[0.08em] text-muted">
                    {project.status}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        </section>

        <section className="rounded-xl border border-line bg-ink-card/50">
          <div className="border-b border-line px-5 py-4">
            <h2 className="text-sm font-semibold text-paper">
              Security posture
            </h2>
          </div>
          <ul className="divide-y divide-line">
            {checks.map((check) => (
              <li key={check.label} className="flex gap-3 px-5 py-3.5">
                <span className="mt-0.5">
                  {check.ok === null ? (
                    <TriangleAlert
                      className="size-3.5 text-ember"
                      aria-hidden="true"
                    />
                  ) : check.ok ? (
                    <Check
                      className="size-3.5 text-signal"
                      aria-hidden="true"
                    />
                  ) : (
                    <TriangleAlert
                      className="size-3.5 text-ember"
                      aria-hidden="true"
                    />
                  )}
                </span>
                <div>
                  <p className="text-xs font-medium text-paper-dim">
                    {check.label}
                  </p>
                  <p className="mt-0.5 text-[0.625rem] leading-5 text-muted">
                    {check.detail}
                  </p>
                </div>
              </li>
            ))}
          </ul>
          <div className="flex items-center gap-2 border-t border-line px-5 py-3 text-[0.625rem] text-muted">
            <ShieldCheck className="size-3.5 text-signal/70" aria-hidden="true" />
            Diagnostics expose status, latency, and model names only.
          </div>
        </section>
      </div>

      <div className="grid gap-3 sm:grid-cols-3">
        {[
          {
            icon: Database,
            label: "Content source",
            value: "Typed site data → JSON snapshot",
          },
          {
            icon: Bot,
            label: "Assistant context",
            value: "Backend retrieval + memory",
          },
          {
            icon: Github,
            label: "GitHub cache",
            value: "Tagged · 1 hour revalidate",
          },
        ].map((item) => {
          const Icon = item.icon;
          return (
            <div
              key={item.label}
              className="flex items-center gap-3 rounded-xl border border-line bg-white/[0.015] px-4 py-3"
            >
              <Icon className="size-4 text-signal/70" aria-hidden="true" />
              <div>
                <p className="font-mono text-[0.5rem] uppercase tracking-[0.12em] text-muted">
                  {item.label}
                </p>
                <p className="mt-0.5 text-xs text-paper-dim">{item.value}</p>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
