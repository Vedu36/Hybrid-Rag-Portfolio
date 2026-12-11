import type { Metadata } from "next";
import {
  ArrowUpRight,
  GitFork,
  Star,
  Users,
} from "lucide-react";
import {
  getProjectCategories,
  projects,
  site,
} from "@/lib/site";
import { getGitHubSnapshot } from "@/lib/github";
import { formatRelativeDate } from "@/lib/utils";
import { ActionLink } from "@/components/ui/action-link";
import { Reveal } from "@/components/ui/reveal";
import { ProjectExplorer } from "@/components/projects/project-explorer";
import { Github } from "@/components/ui/icons";

export const metadata: Metadata = {
  title: "Projects",
  description: `AI engineering case studies by ${site.name}: retrieval, agents, MLOps, tooling, and computer vision.`,
  alternates: { canonical: "/projects" },
};

export default async function ProjectsPage() {
  const github = await getGitHubSnapshot();
  const categories = getProjectCategories();
  const topRepos = [...github.repos]
    .sort((left, right) => right.stars - left.stars)
    .slice(0, 6);

  return (
    <div className="pb-8">
      <section className="relative overflow-hidden pt-36 md:pt-44">
        <div
          className="pointer-events-none absolute left-0 top-16 size-[36rem] rounded-full opacity-30 blur-3xl"
          style={{
            background:
              "radial-gradient(circle, rgba(159,180,255,0.15), transparent 70%)",
          }}
          aria-hidden="true"
        />
        <div className="container-shell relative">
          <Reveal>
            <p className="eyebrow">Projects</p>
          </Reveal>
          <div className="mt-7 grid gap-10 lg:grid-cols-[1.15fr_0.85fr] lg:items-end">
            <Reveal delay={0.06}>
              <h1 className="display max-w-4xl text-[clamp(3.4rem,8vw,7.5rem)] text-paper">
                Work that leaves{" "}
                <span className="italic text-signal">a trail.</span>
              </h1>
            </Reveal>
            <Reveal delay={0.14}>
              <p className="max-w-md text-pretty text-sm leading-7 text-muted md:text-base">
                Case studies are written around the problem, the architecture,
                and the decisions that shaped it. Code and live repository data
                are only a click away.
              </p>
              <div className="mt-7 flex flex-wrap gap-3">
                <ActionLink href={site.githubUrl} external>
                  <Github className="size-4" aria-hidden="true" />
                  GitHub profile
                </ActionLink>
                <ActionLink href="/assistant" variant="secondary">
                  Ask about a project
                </ActionLink>
              </div>
            </Reveal>
          </div>

          <Reveal delay={0.2} className="mt-14">
            <dl className="grid grid-cols-2 gap-px overflow-hidden rounded-2xl border border-line bg-line sm:grid-cols-4">
              {[
                {
                  icon: Github,
                  value: github.profile?.publicRepos ?? "—",
                  label: "public repos",
                },
                {
                  icon: Star,
                  value: github.ok ? github.totalStars : "—",
                  label: "stars",
                },
                {
                  icon: Users,
                  value: github.profile?.followers ?? "—",
                  label: "followers",
                },
                {
                  icon: GitFork,
                  value: github.profile?.following ?? "—",
                  label: "following",
                },
              ].map((stat) => {
                const Icon = stat.icon;
                return (
                  <div key={stat.label} className="bg-ink px-5 py-5">
                    <Icon
                      className="size-3.5 text-signal/70"
                      aria-hidden="true"
                    />
                    <dd className="mt-3 text-2xl font-semibold tracking-[-0.03em] text-paper">
                      {stat.value}
                    </dd>
                    <dt className="mt-0.5 font-mono text-[0.5rem] uppercase tracking-[0.14em] text-muted">
                      {stat.label}
                    </dt>
                  </div>
                );
              })}
            </dl>
          </Reveal>
        </div>
      </section>

      <section className="container-shell section-pad">
        <ProjectExplorer projects={projects} categories={categories} />
      </section>

      <section className="border-y border-line bg-white/[0.015]">
        <div className="container-shell section-pad">
          <Reveal>
            <div className="flex flex-col justify-between gap-5 md:flex-row md:items-end">
              <div>
                <p className="eyebrow">Live from GitHub</p>
                <h2 className="display mt-5 text-[clamp(2.6rem,5vw,4.4rem)] text-paper">
                  Public{" "}
                  <span className="italic text-signal">receipts.</span>
                </h2>
              </div>
              <div className="flex items-center gap-3 font-mono text-[0.5625rem] uppercase tracking-[0.12em] text-muted">
                <span
                  className={`size-1.5 rounded-full ${
                    github.ok ? "bg-signal" : "bg-ember"
                  }`}
                />
                {github.ok
                  ? `Synced ${formatRelativeDate(github.fetchedAt)}`
                  : "GitHub unavailable"}
              </div>
            </div>
          </Reveal>

          {topRepos.length > 0 ? (
            <div className="mt-10 grid gap-px overflow-hidden rounded-2xl border border-line bg-line md:grid-cols-2">
              {topRepos.map((repo) => (
                <a
                  key={repo.fullName}
                  href={repo.url}
                  target="_blank"
                  rel="noreferrer noopener"
                  className="group flex flex-col justify-between gap-8 bg-ink p-6 transition-colors hover:bg-ink-card md:p-7"
                >
                  <div>
                    <div className="flex items-start justify-between gap-4">
                      <p className="text-lg font-semibold tracking-[-0.02em] text-paper">
                        {repo.name}
                      </p>
                      <ArrowUpRight
                        className="size-4 shrink-0 text-muted transition-all group-hover:-translate-y-0.5 group-hover:translate-x-0.5 group-hover:text-signal"
                        aria-hidden="true"
                      />
                    </div>
                    <p className="mt-2 line-clamp-2 text-xs leading-6 text-muted">
                      {repo.description || "Public repository on GitHub."}
                    </p>
                  </div>
                  <div className="flex flex-wrap items-center gap-4 font-mono text-[0.5625rem] uppercase tracking-[0.08em] text-muted">
                    <span>{repo.language ?? "Code"}</span>
                    <span className="inline-flex items-center gap-1">
                      <Star className="size-3" aria-hidden="true" />
                      {repo.stars}
                    </span>
                    <span>{formatRelativeDate(repo.updatedAt)}</span>
                  </div>
                </a>
              ))}
            </div>
          ) : (
            <div className="mt-10 rounded-2xl border border-dashed border-line px-6 py-14 text-center">
              <p className="text-sm text-paper-dim">
                GitHub could not be reached. The case studies remain available.
              </p>
              <a
                href={site.githubUrl}
                target="_blank"
                rel="noreferrer noopener"
                className="mt-4 inline-flex items-center gap-2 font-mono text-[0.625rem] uppercase tracking-[0.12em] text-signal"
              >
                Open GitHub
                <ArrowUpRight className="size-3" aria-hidden="true" />
              </a>
            </div>
          )}
        </div>
      </section>
    </div>
  );
}
