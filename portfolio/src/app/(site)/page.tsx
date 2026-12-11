import Image from "next/image";
import {
  ArrowRight,
  ArrowUpRight,
  Sparkles,
  Star,
} from "lucide-react";
import {
  experience,
  focusAreas,
  getProject,
  nowItems,
  principles,
  projects,
  selectedProjectSlugs,
  site,
  skillGroups,
} from "@/lib/site";
import { getGitHubSnapshot } from "@/lib/github";
import { formatRelativeDate } from "@/lib/utils";
import { ActionLink } from "@/components/ui/action-link";
import { Reveal, Stagger, StaggerItem } from "@/components/ui/reveal";
import { SectionHeading } from "@/components/ui/section-heading";
import { HeroHeadline } from "@/components/home/hero-headline";
import { HeroVisual } from "@/components/home/hero-visual";
import { SkillMarquee } from "@/components/home/skill-marquee";
import { ProjectCard } from "@/components/projects/project-card";
import { Github } from "@/components/ui/icons";

export default async function HomePage() {
  const github = await getGitHubSnapshot();
  const featured = selectedProjectSlugs
    .map((slug) => getProject(slug))
    .filter((project): project is NonNullable<typeof project> => Boolean(project));
  const latestRepos = github.repos.slice(0, 4);
  const contactHref = site.email ? `mailto:${site.email}` : site.githubUrl;
  const contactLabel = site.email ? "Start a conversation" : "Find me on GitHub";

  return (
    <>
      <section className="relative overflow-hidden pt-28 md:pt-36">
        <div
          className="pointer-events-none absolute inset-0 opacity-[0.18]"
          style={{
            backgroundImage:
              "linear-gradient(rgba(242,242,233,0.09) 1px, transparent 1px), linear-gradient(90deg, rgba(242,242,233,0.09) 1px, transparent 1px)",
            backgroundSize: "80px 80px",
            maskImage:
              "linear-gradient(to bottom, black 0%, transparent 72%)",
          }}
          aria-hidden="true"
        />
        <div className="container-shell relative">
          <div className="grid items-center gap-14 pb-16 lg:grid-cols-[1.08fr_0.92fr] lg:gap-10 lg:pb-24">
            <div className="relative z-10">
              <Reveal y={12}>
                <div className="inline-flex items-center gap-2.5 rounded-full border border-line bg-white/[0.035] py-1.5 pl-2 pr-3.5">
                  <span className="signal-dot" aria-hidden="true" />
                  <span className="font-mono text-[0.5625rem] uppercase tracking-[0.16em] text-paper-dim">
                    {site.availability}
                  </span>
                </div>
              </Reveal>

              <HeroHeadline />

              <Reveal delay={0.32} y={18}>
                <p className="mt-7 max-w-xl text-pretty text-sm leading-7 text-muted md:text-base">
                  {site.intro}
                </p>
              </Reveal>

              <Reveal delay={0.42} y={16}>
                <div className="mt-8 flex flex-wrap items-center gap-3">
                  <ActionLink href="/projects" size="lg">
                    Explore selected work
                  </ActionLink>
                  <ActionLink
                    href="/assistant"
                    variant="secondary"
                    size="lg"
                    arrow={false}
                  >
                    <Sparkles className="size-4" aria-hidden="true" />
                    Ask the assistant
                  </ActionLink>
                </div>
              </Reveal>

              <Reveal delay={0.52} y={12}>
                <div className="mt-10 flex flex-wrap items-center gap-x-6 gap-y-3 border-t border-line pt-5 font-mono text-[0.5625rem] uppercase tracking-[0.14em] text-muted">
                  <a
                    href={site.githubUrl}
                    target="_blank"
                    rel="noreferrer noopener"
                    className="inline-flex items-center gap-2 transition-colors hover:text-paper"
                  >
                    <Github className="size-3" aria-hidden="true" />
                    github.com/{site.githubUsername}
                  </a>
                  <span>{site.location}</span>
                  <span className="inline-flex items-center gap-2">
                    <span className="size-1 rounded-full bg-electric" />
                    {site.company}
                  </span>
                </div>
              </Reveal>
            </div>

            <Reveal delay={0.18} y={26} className="relative">
              <HeroVisual />
            </Reveal>
          </div>
        </div>

        <SkillMarquee />
      </section>

      <section className="container-shell">
        <dl className="grid grid-cols-2 border-b border-line md:grid-cols-4">
          {[
            {
              value:
                github.ok && github.profile
                  ? String(github.profile.publicRepos)
                  : "—",
              label: "public repositories",
              detail: github.ok ? "Live from GitHub" : "GitHub unavailable",
            },
            {
              value: String(projects.length).padStart(2, "0"),
              label: "documented systems",
              detail: "Case studies, not screenshots",
            },
            {
              value: String(skillGroups.length).padStart(2, "0"),
              label: "capability groups",
              detail: "AI, engineering, data, product",
            },
            {
              value: "Local",
              label: "first by default",
              detail: "No mandatory cloud dependency",
            },
          ].map((stat, index) => (
            <Reveal
              key={stat.label}
              delay={index * 0.06}
              y={14}
              className="border-line px-1 py-7 odd:border-r md:border-r md:px-5 md:last:border-r-0"
            >
              <dt className="font-mono text-[0.5625rem] uppercase tracking-[0.16em] text-muted">
                {stat.label}
              </dt>
              <dd className="mt-3 text-2xl font-semibold tracking-[-0.04em] text-paper md:text-3xl">
                {stat.value}
              </dd>
              <dd className="mt-1 text-[0.6875rem] text-muted/80">
                {stat.detail}
              </dd>
            </Reveal>
          ))}
        </dl>
      </section>

      <section className="section-pad container-shell" id="work">
        <Reveal>
          <SectionHeading
            eyebrow="Selected work"
            title={
              <>
                Systems built to be{" "}
                <span className="italic text-signal">understood.</span>
              </>
            }
            description="Each case study starts from a concrete failure mode: hallucinated SQL, unsupported answers, silent model drift, or unbounded tool access."
            action={
              <ActionLink href="/projects" variant="secondary">
                All projects
              </ActionLink>
            }
          />
        </Reveal>

        <Stagger className="mt-12 grid gap-5 md:grid-cols-2">
          {featured.map((project, index) => (
            <StaggerItem key={project.slug} className="h-full">
              <ProjectCard project={project} index={index} />
            </StaggerItem>
          ))}
        </Stagger>
      </section>

      <section className="border-y border-line bg-white/[0.015]">
        <div className="container-shell section-pad grid gap-14 lg:grid-cols-[0.9fr_1.1fr] lg:items-start">
          <Reveal className="lg:sticky lg:top-28">
            <p className="eyebrow">About</p>
            <h2 className="display mt-5 max-w-xl text-[clamp(2.8rem,5.8vw,5.4rem)] text-paper">
              Engineer first.{" "}
              <span className="italic text-signal">AI second.</span>
            </h2>
            <p className="mt-6 max-w-md text-sm leading-7 text-muted">
              The model is one component. The interesting work is everything
              around it: contracts, context, evaluation, interfaces, and the
              courage to say “I don’t know.”
            </p>
            <div className="mt-8">
              <ActionLink href="/about" variant="secondary">
                Read the full story
              </ActionLink>
            </div>
          </Reveal>

          <div>
            <Reveal className="flex flex-col gap-6 border-b border-line pb-10 sm:flex-row sm:items-center">
              <div className="relative size-24 shrink-0 overflow-hidden rounded-2xl border border-line bg-ink-card">
                {github.profile?.avatarUrl ? (
                  <Image
                    src={github.profile.avatarUrl}
                    alt={`Portrait of ${site.name}`}
                    fill
                    sizes="96px"
                    className="object-cover"
                  />
                ) : (
                  <span className="grid h-full place-items-center font-display text-3xl text-signal">
                    {site.initials}
                  </span>
                )}
              </div>
              <div>
                <p className="text-lg font-semibold tracking-[-0.02em] text-paper">
                  {site.name}
                </p>
                <p className="mt-1 text-sm text-muted">
                  {site.role} at {site.company}
                </p>
                <div className="mt-3 flex flex-wrap gap-1.5">
                  {focusAreas.slice(0, 3).map((item) => (
                    <span
                      key={item}
                      className="rounded-full border border-line px-2.5 py-1 font-mono text-[0.5rem] uppercase tracking-[0.12em] text-paper-dim"
                    >
                      {item}
                    </span>
                  ))}
                </div>
              </div>
            </Reveal>

            <Stagger className="mt-2 grid sm:grid-cols-2">
              {principles.map((principle) => (
                <StaggerItem
                  key={principle.number}
                  className="border-b border-line py-7 sm:odd:pr-8 sm:even:border-l sm:even:pl-8"
                >
                  <span className="font-mono text-[0.5625rem] tracking-[0.16em] text-signal/70">
                    {principle.number}
                  </span>
                  <h3 className="mt-3 text-sm font-semibold text-paper">
                    {principle.title}
                  </h3>
                  <p className="mt-2 text-[0.8125rem] leading-6 text-muted">
                    {principle.body}
                  </p>
                </StaggerItem>
              ))}
            </Stagger>
          </div>
        </div>
      </section>

      <section className="section-pad container-shell">
        <div className="grid gap-12 lg:grid-cols-[0.72fr_1.28fr] lg:gap-20">
          <Reveal>
            <p className="eyebrow">Experience</p>
            <h2 className="display mt-5 text-[clamp(2.8rem,5.4vw,5rem)] text-paper">
              In the{" "}
              <span className="italic text-signal">arena.</span>
            </h2>
            <p className="mt-5 max-w-sm text-sm leading-7 text-muted">
              Shipping AI features requires more than model access. It requires
              product judgment and the willingness to own the whole path.
            </p>
            <div className="mt-8">
              <ActionLink href="/experience" variant="secondary">
                Full experience
              </ActionLink>
            </div>
          </Reveal>

          <div className="border-t border-line">
            {experience.map((role, index) => (
              <Reveal
                key={role.company}
                delay={index * 0.08}
                className="grid gap-4 border-b border-line py-7 sm:grid-cols-[0.45fr_1fr] sm:gap-8"
              >
                <div>
                  <p className="font-mono text-[0.5625rem] uppercase tracking-[0.14em] text-muted">
                    {role.period}
                  </p>
                  {role.current ? (
                    <span className="mt-3 inline-flex items-center gap-2 rounded-full border border-signal/25 bg-signal/[0.06] px-2.5 py-1 font-mono text-[0.5rem] uppercase tracking-[0.1em] text-signal">
                      <span className="signal-dot !size-1" />
                      Current
                    </span>
                  ) : null}
                </div>
                <div>
                  <h3 className="text-lg font-semibold tracking-[-0.02em] text-paper">
                    {role.role}
                  </h3>
                  <p className="mt-1 text-sm text-paper-dim">
                    {role.company} · {role.location}
                  </p>
                  <p className="mt-3 max-w-xl text-[0.8125rem] leading-6 text-muted">
                    {role.summary}
                  </p>
                </div>
              </Reveal>
            ))}
          </div>
        </div>
      </section>

      <section className="border-y border-line bg-white/[0.015]">
        <div className="container-shell section-pad">
          <Reveal>
            <SectionHeading
              eyebrow="Capabilities"
              title={
                <>
                  Depth where it{" "}
                  <span className="italic text-signal">compounds.</span>
                </>
              }
              description="No percentage bars. Just the systems, tools, and habits I reach for when the work gets real."
              action={
                <ActionLink href="/skills" variant="secondary">
                  Skill map
                </ActionLink>
              }
            />
          </Reveal>

          <Stagger className="mt-12 grid gap-px overflow-hidden rounded-2xl border border-line bg-line sm:grid-cols-2 lg:grid-cols-4">
            {skillGroups.map((group) => (
              <StaggerItem
                key={group.title}
                className="group bg-ink p-6 transition-colors duration-300 hover:bg-ink-card md:p-7"
              >
                <span className="font-mono text-[0.5625rem] tracking-[0.16em] text-signal/70">
                  {group.signal}
                </span>
                <h3 className="mt-5 text-lg font-semibold tracking-[-0.02em] text-paper">
                  {group.title}
                </h3>
                <p className="mt-2 min-h-16 text-xs leading-5 text-muted">
                  {group.description}
                </p>
                <ul className="mt-5 space-y-2 border-t border-line pt-4">
                  {group.items.slice(0, 4).map((item) => (
                    <li
                      key={item}
                      className="flex items-start gap-2 text-[0.75rem] text-paper-dim"
                    >
                      <span className="mt-1.5 size-1 shrink-0 rounded-full bg-signal/60" />
                      {item}
                    </li>
                  ))}
                </ul>
              </StaggerItem>
            ))}
          </Stagger>
        </div>
      </section>

      <section className="section-pad container-shell">
        <div className="grid gap-12 lg:grid-cols-[0.8fr_1.2fr] lg:gap-20">
          <Reveal>
            <p className="eyebrow">Built in public</p>
            <h2 className="display mt-5 text-[clamp(2.8rem,5.4vw,5rem)] text-paper">
              Receipts, not{" "}
              <span className="italic text-signal">rhetoric.</span>
            </h2>
            <p className="mt-5 max-w-sm text-sm leading-7 text-muted">
              GitHub is wired into this site. The repository data below is
              fetched live and cached, not hard-coded into a mock card.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <ActionLink href={site.githubUrl} external variant="secondary">
                Open GitHub
              </ActionLink>
              <span className="inline-flex items-center gap-2 rounded-full border border-line px-3 font-mono text-[0.5625rem] uppercase tracking-[0.12em] text-muted">
                <span
                  className={`size-1.5 rounded-full ${
                    github.ok ? "bg-signal" : "bg-ember"
                  }`}
                />
                {github.ok ? "API connected" : "API unavailable"}
              </span>
            </div>
          </Reveal>

          <div className="rounded-2xl border border-line bg-ink-card/50">
            <div className="flex items-center justify-between border-b border-line px-5 py-4">
              <span className="font-mono text-[0.5625rem] uppercase tracking-[0.16em] text-muted">
                Recently updated repositories
              </span>
              <span className="font-mono text-[0.5625rem] text-muted">
                @{site.githubUsername}
              </span>
            </div>

            {latestRepos.length > 0 ? (
              <ul className="divide-y divide-line">
                {latestRepos.map((repo) => (
                  <li key={repo.name}>
                    <a
                      href={repo.url}
                      target="_blank"
                      rel="noreferrer noopener"
                      className="group flex items-center justify-between gap-5 px-5 py-4 transition-colors hover:bg-white/[0.025]"
                    >
                      <div className="min-w-0">
                        <p className="flex items-center gap-2 truncate text-sm font-medium text-paper">
                          {repo.name}
                          <ArrowUpRight
                            className="size-3 shrink-0 text-muted transition-all group-hover:-translate-y-0.5 group-hover:translate-x-0.5 group-hover:text-signal"
                            aria-hidden="true"
                          />
                        </p>
                        <p className="mt-1 flex items-center gap-3 font-mono text-[0.5625rem] uppercase tracking-[0.08em] text-muted">
                          <span>{repo.language ?? "Code"}</span>
                          <span>{formatRelativeDate(repo.updatedAt)}</span>
                        </p>
                      </div>
                      <span className="inline-flex shrink-0 items-center gap-1 font-mono text-[0.625rem] text-muted">
                        <Star className="size-3" aria-hidden="true" />
                        {repo.stars}
                      </span>
                    </a>
                  </li>
                ))}
              </ul>
            ) : (
              <div className="px-5 py-12 text-center">
                <p className="text-sm text-paper-dim">
                  Live GitHub data is unavailable right now.
                </p>
                <p className="mx-auto mt-2 max-w-sm text-xs leading-5 text-muted">
                  The site is designed to degrade honestly. Open the profile
                  directly to see current repositories.
                </p>
                <a
                  href={site.githubUrl}
                  target="_blank"
                  rel="noreferrer noopener"
                  className="mt-5 inline-flex items-center gap-2 font-mono text-[0.625rem] uppercase tracking-[0.12em] text-signal"
                >
                  Visit GitHub
                  <ArrowUpRight className="size-3" aria-hidden="true" />
                </a>
              </div>
            )}
          </div>
        </div>
      </section>

      <section className="border-t border-line">
        <div className="container-shell section-pad grid gap-12 lg:grid-cols-[0.85fr_1.15fr] lg:gap-20">
          <Reveal>
            <p className="eyebrow">Now</p>
            <h2 className="display mt-5 text-[clamp(2.8rem,5.4vw,5rem)] text-paper">
              What has my{" "}
              <span className="italic text-signal">attention.</span>
            </h2>
          </Reveal>
          <div>
            <Stagger className="space-y-0 border-t border-line">
              {nowItems.map((item, index) => (
                <StaggerItem
                  key={item}
                  className="flex items-start gap-5 border-b border-line py-6"
                >
                  <span className="mt-1 font-mono text-[0.5625rem] tracking-[0.16em] text-signal/70">
                    0{index + 1}
                  </span>
                  <p className="text-pretty text-sm leading-7 text-paper-dim">
                    {item}
                  </p>
                </StaggerItem>
              ))}
            </Stagger>
            <Reveal delay={0.15} className="mt-8">
              <a
                href={contactHref}
                target="_blank"
                rel="noreferrer noopener"
                className="group inline-flex items-center gap-3 text-sm font-medium text-paper"
              >
                {contactLabel}
                <span className="grid size-8 place-items-center rounded-full border border-line transition-colors group-hover:border-signal/40 group-hover:text-signal">
                  <ArrowRight className="size-3.5" aria-hidden="true" />
                </span>
              </a>
            </Reveal>
          </div>
        </div>
      </section>
    </>
  );
}
