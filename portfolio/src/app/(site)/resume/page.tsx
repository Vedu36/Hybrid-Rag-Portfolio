import type { Metadata } from "next";
import { ArrowUpRight, Download, Mail } from "lucide-react";
import { experience, projects, site, skillGroups } from "@/lib/site";
import { Github } from "@/components/ui/icons";
import { ActionLink } from "@/components/ui/action-link";
import { Reveal } from "@/components/ui/reveal";
import { PrintButton } from "@/components/resume/print-button";

export const metadata: Metadata = {
  title: "Resume",
  description: `Resume of ${site.name}, AI engineer focused on retrieval, agents, MCP tooling, and production AI systems.`,
  alternates: { canonical: "/resume" },
};

export default function ResumePage() {
  const downloadHref = site.resumeUrl ?? "/api/resume";

  return (
    <div className="pb-8">
      <section className="container-shell pt-36 md:pt-44">
        <Reveal>
          <div className="flex flex-col justify-between gap-8 border-b border-line pb-10 md:flex-row md:items-end">
            <div>
              <p className="eyebrow">Resume</p>
              <h1 className="display mt-5 text-[clamp(3.2rem,7vw,6.8rem)] text-paper">
                The concise{" "}
                <span className="italic text-signal">version.</span>
              </h1>
              <p className="mt-5 max-w-xl text-sm leading-7 text-muted">
                A clean, current summary of the work. Download the generated
                PDF, print this page, or read the longer case studies.
              </p>
            </div>
            <div className="flex flex-wrap gap-3 no-print">
              <ActionLink href={downloadHref} external download>
                <Download className="size-4" aria-hidden="true" />
                Download PDF
              </ActionLink>
              <PrintButton />
            </div>
          </div>
        </Reveal>
      </section>

      <section className="container-shell pt-10 print:pt-0">
        <Reveal>
          <article className="resume-sheet mx-auto max-w-4xl overflow-hidden rounded-2xl bg-[#f3f2e9] text-[#151610] shadow-[0_30px_100px_-30px_rgba(0,0,0,0.8)] print:max-w-none print:rounded-none print:shadow-none">
            <header className="border-b border-black/10 px-7 py-8 md:px-11 md:py-10">
              <div className="flex flex-col justify-between gap-6 md:flex-row md:items-start">
                <div>
                  <h2 className="font-display text-4xl tracking-[-0.03em] md:text-5xl">
                    {site.name}
                  </h2>
                  <p className="mt-2 font-mono text-[0.625rem] uppercase tracking-[0.16em] text-black/55">
                    {site.role} / {site.company}
                  </p>
                </div>
                <div className="flex flex-col gap-1.5 text-[0.6875rem] text-black/60 md:items-end">
                  <span>{site.location}</span>
                  <a
                    href={site.githubUrl}
                    target="_blank"
                    rel="noreferrer noopener"
                    className="inline-flex items-center gap-1.5 transition-colors hover:text-black"
                  >
                    github.com/{site.githubUsername}
                    <ArrowUpRight className="size-3" aria-hidden="true" />
                  </a>
                  {site.email ? (
                    <a
                      href={`mailto:${site.email}`}
                      className="inline-flex items-center gap-1.5 transition-colors hover:text-black"
                    >
                      {site.email}
                    </a>
                  ) : null}
                </div>
              </div>
              <p className="mt-6 max-w-2xl text-[0.8125rem] leading-6 text-black/70">
                {site.shortBio}
              </p>
            </header>

            <div className="grid gap-10 px-7 py-8 md:grid-cols-[1.35fr_0.65fr] md:px-11 md:py-10">
              <div>
                <section aria-labelledby="resume-experience">
                  <h3
                    id="resume-experience"
                    className="font-mono text-[0.5625rem] font-semibold uppercase tracking-[0.18em] text-black/45"
                  >
                    Experience
                  </h3>
                  <div className="mt-4 space-y-6">
                    {experience.map((role) => (
                      <div key={role.company}>
                        <div className="flex flex-wrap items-baseline justify-between gap-2">
                          <h4 className="text-sm font-bold">
                            {role.role} / {role.company}
                          </h4>
                          <span className="font-mono text-[0.5625rem] uppercase tracking-[0.1em] text-black/45">
                            {role.period}
                          </span>
                        </div>
                        <p className="mt-0.5 text-[0.6875rem] text-black/50">
                          {role.location}
                        </p>
                        <p className="mt-2 text-[0.75rem] leading-5 text-black/65">
                          {role.summary}
                        </p>
                        <ul className="mt-2.5 space-y-1.5">
                          {role.responsibilities.slice(0, 3).map((item) => (
                            <li
                              key={item}
                              className="flex items-start gap-2 text-[0.75rem] leading-5 text-black/70"
                            >
                              <span className="mt-2 size-1 shrink-0 rounded-full bg-black/30" />
                              {item}
                            </li>
                          ))}
                        </ul>
                      </div>
                    ))}
                  </div>
                </section>

                <section
                  aria-labelledby="resume-projects"
                  className="mt-9 border-t border-black/10 pt-6"
                >
                  <h3
                    id="resume-projects"
                    className="font-mono text-[0.5625rem] font-semibold uppercase tracking-[0.18em] text-black/45"
                  >
                    Selected projects
                  </h3>
                  <div className="mt-4 space-y-4">
                    {projects
                      .filter((project) => project.featured)
                      .slice(0, 4)
                      .map((project) => (
                        <div key={project.slug}>
                          <div className="flex flex-wrap items-baseline justify-between gap-2">
                            <h4 className="text-[0.8125rem] font-bold">
                              {project.title}
                            </h4>
                            <span className="font-mono text-[0.5rem] uppercase tracking-[0.1em] text-black/40">
                              {project.year}
                            </span>
                          </div>
                          <p className="mt-1 text-[0.75rem] leading-5 text-black/65">
                            {project.summary}
                          </p>
                          <p className="mt-1 font-mono text-[0.5625rem] uppercase tracking-[0.06em] text-black/40">
                            {project.stack.join(" / ")}
                          </p>
                        </div>
                      ))}
                  </div>
                </section>
              </div>

              <aside>
                <section aria-labelledby="resume-skills">
                  <h3
                    id="resume-skills"
                    className="font-mono text-[0.5625rem] font-semibold uppercase tracking-[0.18em] text-black/45"
                  >
                    Capabilities
                  </h3>
                  <div className="mt-4 space-y-4">
                    {skillGroups.map((group) => (
                      <div key={group.title}>
                        <h4 className="text-[0.75rem] font-bold">
                          {group.title}
                        </h4>
                        <p className="mt-1 text-[0.6875rem] leading-5 text-black/60">
                          {group.items.join(", ")}
                        </p>
                      </div>
                    ))}
                  </div>
                </section>

                <section
                  aria-labelledby="resume-links"
                  className="mt-8 border-t border-black/10 pt-5"
                >
                  <h3
                    id="resume-links"
                    className="font-mono text-[0.5625rem] font-semibold uppercase tracking-[0.18em] text-black/45"
                  >
                    Links
                  </h3>
                  <div className="mt-3 space-y-2">
                    <a
                      href={site.githubUrl}
                      target="_blank"
                      rel="noreferrer noopener"
                      className="flex items-center gap-2 text-[0.75rem] text-black/65 transition-colors hover:text-black"
                    >
                      <Github className="size-3.5" aria-hidden="true" />
                      GitHub
                    </a>
                    {site.email ? (
                      <a
                        href={`mailto:${site.email}`}
                        className="flex items-center gap-2 text-[0.75rem] text-black/65 transition-colors hover:text-black"
                      >
                        <Mail className="size-3.5" aria-hidden="true" />
                        Email
                      </a>
                    ) : null}
                  </div>
                </section>

                <section className="mt-8 rounded-lg bg-black/[0.04] p-4">
                  <p className="font-mono text-[0.5rem] uppercase tracking-[0.16em] text-black/45">
                    Current status
                  </p>
                  <p className="mt-2 text-[0.6875rem] leading-5 text-black/65">
                    {site.availability}. Based in India, working remotely with
                    teams across time zones.
                  </p>
                </section>
              </aside>
            </div>

            <footer className="flex flex-wrap items-center justify-between gap-2 border-t border-black/10 px-7 py-4 font-mono text-[0.5rem] uppercase tracking-[0.12em] text-black/40 md:px-11">
              <span>{site.name}</span>
              <span>Generated from the current portfolio content</span>
            </footer>
          </article>
        </Reveal>

        <Reveal delay={0.1} className="mx-auto mt-8 max-w-4xl no-print">
          <p className="text-center font-mono text-[0.5625rem] uppercase tracking-[0.12em] text-muted">
            {site.resumeUrl
              ? "The download links to the hosted PDF configured for this deployment."
              : "The PDF is generated server-side from this same content. No stale file to forget."}
          </p>
        </Reveal>
      </section>
    </div>
  );
}
