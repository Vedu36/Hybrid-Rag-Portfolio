import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import {
  ArrowLeft,
  ArrowRight,
  ExternalLink,
  GitFork,
  Star,
} from "lucide-react";
import {
  getAdjacentProjects,
  getProject,
  projects,
  site,
} from "@/lib/site";
import { getGitHubRepo } from "@/lib/github";
import { formatRelativeDate } from "@/lib/utils";
import { ActionLink } from "@/components/ui/action-link";
import { ProjectArtwork } from "@/components/ui/project-artwork";
import { Reveal } from "@/components/ui/reveal";
import { CaseStudyTabs } from "@/components/projects/case-study-tabs";
import { Github } from "@/components/ui/icons";

export function generateStaticParams() {
  return projects.map((project) => ({ slug: project.slug }));
}

export async function generateMetadata({
  params,
}: {
  params: Promise<{ slug: string }>;
}): Promise<Metadata> {
  const { slug } = await params;
  const project = getProject(slug);

  if (!project) return { title: "Project not found" };

  return {
    title: project.title,
    description: project.summary,
    alternates: { canonical: `/projects/${project.slug}` },
    openGraph: {
      title: `${project.title} — ${site.name}`,
      description: project.summary,
      type: "article",
    },
  };
}

export default async function ProjectPage({
  params,
}: {
  params: Promise<{ slug: string }>;
}) {
  const { slug } = await params;
  const project = getProject(slug);
  if (!project) notFound();

  const [repo, adjacent] = await Promise.all([
    getGitHubRepo(project.repo),
    Promise.resolve(getAdjacentProjects(project.slug)),
  ]);

  return (
    <div className="pb-10">
      <section className="relative overflow-hidden pt-32 md:pt-40">
        <div
          className="pointer-events-none absolute right-0 top-0 size-[42rem] rounded-full opacity-30 blur-3xl"
          style={{
            background: `radial-gradient(circle, ${project.accent}22, transparent 68%)`,
          }}
          aria-hidden="true"
        />
        <div className="container-shell relative">
          <Reveal>
            <Link
              href="/projects"
              className="inline-flex items-center gap-2 font-mono text-[0.5625rem] uppercase tracking-[0.16em] text-muted transition-colors hover:text-paper"
            >
              <ArrowLeft className="size-3" aria-hidden="true" />
              All projects
            </Link>
          </Reveal>

          <div className="mt-8 grid gap-10 lg:grid-cols-[1.15fr_0.85fr] lg:items-end">
            <Reveal delay={0.05}>
              <div className="flex flex-wrap items-center gap-3">
                <span
                  className="rounded-full border px-3 py-1 font-mono text-[0.5rem] uppercase tracking-[0.14em]"
                  style={{
                    color: project.accent,
                    borderColor: `${project.accent}44`,
                    backgroundColor: `${project.accent}0d`,
                  }}
                >
                  {project.category}
                </span>
                <span className="font-mono text-[0.5625rem] uppercase tracking-[0.14em] text-muted">
                  {project.year}
                </span>
                <span className="font-mono text-[0.5625rem] uppercase tracking-[0.14em] text-muted">
                  {project.status}
                </span>
              </div>
              <h1 className="display mt-6 max-w-4xl text-[clamp(3rem,7vw,6.8rem)] text-paper">
                {project.title}
              </h1>
              <p className="mt-5 max-w-2xl text-pretty text-base leading-8 text-muted md:text-lg">
                {project.summary}
              </p>
            </Reveal>

            <Reveal delay={0.14}>
              <dl className="grid grid-cols-2 gap-px overflow-hidden rounded-xl border border-line bg-line">
                {[
                  { label: "Role", value: project.role },
                  { label: "Timeline", value: project.timeline },
                  { label: "Year", value: project.year },
                  { label: "Status", value: project.status },
                ].map((item) => (
                  <div key={item.label} className="bg-ink p-4">
                    <dt className="font-mono text-[0.5rem] uppercase tracking-[0.16em] text-muted">
                      {item.label}
                    </dt>
                    <dd className="mt-2 text-xs text-paper-dim">
                      {item.value}
                    </dd>
                  </div>
                ))}
              </dl>
              <div className="mt-4 flex flex-wrap gap-2">
                <ActionLink href={`${site.githubUrl}/${project.repo}`} external size="sm">
                  <Github className="size-3.5" aria-hidden="true" />
                  Repository
                </ActionLink>
                {project.liveUrl ? (
                  <ActionLink
                    href={project.liveUrl}
                    external
                    variant="secondary"
                    size="sm"
                  >
                    <ExternalLink className="size-3.5" aria-hidden="true" />
                    Live demo
                  </ActionLink>
                ) : null}
              </div>
            </Reveal>
          </div>

          <Reveal delay={0.18} className="mt-12">
            <div className="overflow-hidden rounded-2xl border border-line">
              <ProjectArtwork project={project} className="aspect-[21/8]" />
            </div>
          </Reveal>
        </div>
      </section>

      <section className="container-shell py-16 md:py-20">
        <div className="grid gap-12 lg:grid-cols-[1fr_18rem] lg:gap-16">
          <div>
            <CaseStudyTabs project={project} />
          </div>

          <aside className="lg:sticky lg:top-28 lg:self-start">
            <div className="rounded-xl border border-line bg-ink-card/60 p-5">
              <div className="flex items-center justify-between">
                <p className="font-mono text-[0.5625rem] uppercase tracking-[0.16em] text-muted">
                  Repository
                </p>
                <Github className="size-4 text-paper-dim" aria-hidden="true" />
              </div>

              {repo ? (
                <>
                  <a
                    href={repo.url}
                    target="_blank"
                    rel="noreferrer noopener"
                    className="group mt-4 block"
                  >
                    <p className="truncate text-sm font-medium text-paper transition-colors group-hover:text-signal">
                      {repo.name}
                    </p>
                    <p className="mt-1 text-[0.6875rem] leading-5 text-muted">
                      {repo.description || "Public repository on GitHub."}
                    </p>
                  </a>
                  <dl className="mt-5 grid grid-cols-2 gap-3 border-t border-line pt-4">
                    <div>
                      <dt className="font-mono text-[0.5rem] uppercase tracking-[0.12em] text-muted">
                        Stars
                      </dt>
                      <dd className="mt-1 inline-flex items-center gap-1.5 text-sm text-paper-dim">
                        <Star className="size-3 text-signal/70" aria-hidden="true" />
                        {repo.stars}
                      </dd>
                    </div>
                    <div>
                      <dt className="font-mono text-[0.5rem] uppercase tracking-[0.12em] text-muted">
                        Forks
                      </dt>
                      <dd className="mt-1 inline-flex items-center gap-1.5 text-sm text-paper-dim">
                        <GitFork className="size-3 text-signal/70" aria-hidden="true" />
                        {repo.forks}
                      </dd>
                    </div>
                    <div>
                      <dt className="font-mono text-[0.5rem] uppercase tracking-[0.12em] text-muted">
                        Language
                      </dt>
                      <dd className="mt-1 text-sm text-paper-dim">
                        {repo.language ?? "—"}
                      </dd>
                    </div>
                    <div>
                      <dt className="font-mono text-[0.5rem] uppercase tracking-[0.12em] text-muted">
                        Updated
                      </dt>
                      <dd className="mt-1 text-sm text-paper-dim">
                        {formatRelativeDate(repo.updatedAt)}
                      </dd>
                    </div>
                  </dl>
                  <a
                    href={repo.url}
                    target="_blank"
                    rel="noreferrer noopener"
                    className="mt-5 flex h-9 items-center justify-center gap-2 rounded-full border border-line font-mono text-[0.5625rem] uppercase tracking-[0.12em] text-paper-dim transition-colors hover:border-signal/40 hover:text-signal"
                  >
                    View source
                    <ExternalLink className="size-3" aria-hidden="true" />
                  </a>
                </>
              ) : (
                <div className="mt-4">
                  <p className="text-sm text-paper-dim">
                    Live repository metadata is unavailable.
                  </p>
                  <p className="mt-2 text-xs leading-5 text-muted">
                    The source link still works. GitHub may be rate-limited or
                    offline.
                  </p>
                  <a
                    href={`${site.githubUrl}/${project.repo}`}
                    target="_blank"
                    rel="noreferrer noopener"
                    className="mt-4 inline-flex items-center gap-2 font-mono text-[0.5625rem] uppercase tracking-[0.12em] text-signal"
                  >
                    Open repository
                    <ExternalLink className="size-3" aria-hidden="true" />
                  </a>
                </div>
              )}
            </div>

            <div className="mt-4 rounded-xl border border-line bg-ink-card/40 p-5">
              <p className="font-mono text-[0.5625rem] uppercase tracking-[0.16em] text-muted">
                Stack
              </p>
              <ul className="mt-4 flex flex-wrap gap-1.5">
                {project.stack.map((item) => (
                  <li
                    key={item}
                    className="rounded-full border border-line px-2.5 py-1 font-mono text-[0.5rem] uppercase tracking-[0.08em] text-paper-dim"
                  >
                    {item}
                  </li>
                ))}
              </ul>
            </div>
          </aside>
        </div>
      </section>

      <section className="container-shell border-t border-line pt-10">
        <div className="grid gap-4 md:grid-cols-2">
          {[
            { project: adjacent.previous, label: "Previous", icon: ArrowLeft },
            { project: adjacent.next, label: "Next", icon: ArrowRight },
          ].map((item) =>
            item.project ? (
              <Link
                key={item.label}
                href={`/projects/${item.project.slug}`}
                className="group flex items-center justify-between gap-5 rounded-xl border border-line bg-white/[0.015] p-5 transition-colors hover:border-line-strong hover:bg-white/[0.03] md:p-6"
              >
                <div>
                  <p className="font-mono text-[0.5rem] uppercase tracking-[0.16em] text-muted">
                    {item.label}
                  </p>
                  <p className="mt-2 text-sm font-medium text-paper transition-colors group-hover:text-signal">
                    {item.project.title}
                  </p>
                </div>
                <item.icon
                  className="size-4 shrink-0 text-muted transition-all group-hover:text-signal"
                  aria-hidden="true"
                />
              </Link>
            ) : null,
          )}
        </div>
      </section>
    </div>
  );
}
