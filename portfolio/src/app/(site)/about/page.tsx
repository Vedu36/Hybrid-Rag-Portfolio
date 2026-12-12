import type { Metadata } from "next";
import Image from "next/image";
import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import { getGitHubSnapshot } from "@/lib/github";
import { Github } from "@/components/ui/icons";
import { nowItems, principles, site } from "@/lib/site";
import { ActionLink } from "@/components/ui/action-link";
import { Reveal, Stagger, StaggerItem } from "@/components/ui/reveal";

export const metadata: Metadata = {
  title: "About",
  description: `About ${site.name}, an AI engineer focused on retrieval, agents, and reliable AI systems.`,
  alternates: { canonical: "/about" },
};

const workSteps = [
  {
    number: "01",
    title: "Frame the failure",
    body: "Start with what must not happen: the hallucinated join, the unsupported claim, the tool with too much access. That defines the system more honestly than a feature list.",
  },
  {
    number: "02",
    title: "Build the narrow path",
    body: "Create the smallest end-to-end slice that produces a useful signal. Instrument it early. Complexity gets added only when the evidence asks for it.",
  },
  {
    number: "03",
    title: "Make behavior legible",
    body: "Expose sources, decisions, and uncertainty in the interface. A system people can inspect is a system they can trust, correct, and improve.",
  },
];

export default async function AboutPage() {
  const github = await getGitHubSnapshot();

  return (
    <div className="pb-8">
      <section className="relative overflow-hidden pt-36 md:pt-44">
        <div
          className="pointer-events-none absolute right-0 top-20 size-[38rem] rounded-full opacity-40 blur-3xl"
          style={{
            background:
              "radial-gradient(circle, rgba(217,255,99,0.12), transparent 68%)",
          }}
          aria-hidden="true"
        />
        <div className="container-shell relative">
          <Reveal y={12}>
            <p className="eyebrow">About</p>
          </Reveal>
          <div className="mt-7 grid gap-12 lg:grid-cols-[1.08fr_0.92fr] lg:items-end">
            <Reveal delay={0.06}>
              <h1 className="display max-w-4xl text-[clamp(3.4rem,8vw,7.5rem)] text-paper">
                Engineer first.
                <br />
                <span className="italic text-signal">AI second.</span>
              </h1>
              <p className="mt-8 max-w-2xl text-pretty text-base leading-8 text-muted md:text-lg">
                {site.intro}
              </p>
            </Reveal>

            <Reveal delay={0.16}>
              <div className="relative overflow-hidden rounded-2xl border border-line bg-ink-card/60">
                <div className="relative aspect-[4/3] overflow-hidden">
                  {github.profile?.avatarUrl ? (
                    <Image
                      src={github.profile.avatarUrl}
                      alt={`Portrait of ${site.name}`}
                      fill
                      priority
                      sizes="(min-width: 1024px) 34vw, 100vw"
                      className="object-cover grayscale transition-all duration-700 hover:grayscale-0"
                    />
                  ) : (
                    <div className="grid h-full place-items-center bg-[radial-gradient(circle_at_center,rgba(217,255,99,0.1),transparent_65%)] font-display text-8xl text-signal">
                      {site.initials}
                    </div>
                  )}
                  <div className="absolute inset-0 bg-gradient-to-t from-ink-card via-transparent to-transparent" />
                  <div className="absolute left-4 top-4 inline-flex items-center gap-2 rounded-full border border-line bg-ink/70 px-3 py-1.5 font-mono text-[0.5rem] uppercase tracking-[0.14em] text-paper-dim backdrop-blur-md">
                    <span className="signal-dot !size-1.5" />
                    {site.availability}
                  </div>
                </div>
                <div className="p-5">
                  <p className="text-lg font-semibold tracking-[-0.02em] text-paper">
                    {site.name}
                  </p>
                  <p className="mt-1 text-sm text-muted">
                    {site.role} · {site.company}
                  </p>
                  <div className="mt-4 grid grid-cols-2 gap-3 border-t border-line pt-4 font-mono text-[0.5625rem] uppercase tracking-[0.1em] text-muted">
                    <span>Base / India</span>
                    <span>Mode / Remote</span>
                    <span>Focus / Applied AI</span>
                    <span className="inline-flex items-center gap-1.5">
                      GitHub /
                      <span className="text-paper-dim">
                        {github.ok && github.profile
                          ? github.profile.publicRepos
                          : "—"}
                      </span>
                    </span>
                  </div>
                </div>
              </div>
            </Reveal>
          </div>
        </div>
      </section>

      <section className="container-shell section-pad">
        <div className="grid gap-14 border-t border-line pt-14 lg:grid-cols-[0.7fr_1.3fr] lg:gap-24">
          <Reveal>
            <p className="eyebrow">The short version</p>
            <h2 className="display mt-5 text-[clamp(2.6rem,4.8vw,4.4rem)] text-paper">
              I like the part after the demo.
            </h2>
          </Reveal>
          <div className="prose-portfolio max-w-2xl">
            <Reveal>
              <p>
                The first version of an AI feature is usually easy. The model
                responds, the interface renders, and everyone feels momentum.
                The real engineering starts when the input is ambiguous, the
                retrieval misses, the provider changes, the tool fails halfway
                through, or the answer sounds perfect and is wrong.
              </p>
            </Reveal>
            <Reveal delay={0.08}>
              <p>
                My work sits in that second phase. I build retrieval pipelines,
                agent workflows, and evaluation loops that make model behavior
                inspectable. I care about typed contracts, narrow permissions,
                graceful degradation, and interfaces that tell the truth about
                what happened.
              </p>
            </Reveal>
            <Reveal delay={0.16}>
              <p>
                At {site.company}, I work across AI features and the full-stack
                systems around them. Independently, I build public projects to
                pressure-test ideas: schema-aware SQL generation, grounded
                document QA, tool-using research agents, drift-triggered MLOps,
                and the MCP tool boundary in a discontinued platform experiment.
              </p>
            </Reveal>
            <Reveal delay={0.24}>
              <div className="mt-10 flex flex-wrap gap-3">
                <ActionLink href="/projects">See the work</ActionLink>
                <ActionLink
                  href={site.githubUrl}
                  external
                  variant="secondary"
                  arrow={false}
                >
                  <Github className="size-4" aria-hidden="true" />
                  GitHub
                </ActionLink>
              </div>
            </Reveal>
          </div>
        </div>
      </section>

      <section className="border-y border-line bg-white/[0.015]">
        <div className="container-shell section-pad">
          <Reveal>
            <p className="eyebrow">Operating principles</p>
            <h2 className="display mt-5 max-w-3xl text-[clamp(2.8rem,5.4vw,5rem)] text-paper">
              The defaults I keep{" "}
              <span className="italic text-signal">coming back to.</span>
            </h2>
          </Reveal>

          <Stagger className="mt-12 grid gap-px overflow-hidden rounded-2xl border border-line bg-line md:grid-cols-2">
            {principles.map((principle) => (
              <StaggerItem
                key={principle.number}
                className="group bg-ink p-7 transition-colors duration-300 hover:bg-ink-card md:p-10"
              >
                <span className="font-mono text-[0.625rem] tracking-[0.18em] text-signal/70">
                  {principle.number}
                </span>
                <h3 className="mt-6 text-xl font-semibold tracking-[-0.025em] text-paper">
                  {principle.title}
                </h3>
                <p className="mt-3 max-w-md text-sm leading-7 text-muted">
                  {principle.body}
                </p>
              </StaggerItem>
            ))}
          </Stagger>
        </div>
      </section>

      <section className="container-shell section-pad">
        <div className="grid gap-14 lg:grid-cols-[0.7fr_1.3fr] lg:gap-24">
          <Reveal>
            <p className="eyebrow">How I work</p>
            <h2 className="display mt-5 text-[clamp(2.6rem,4.8vw,4.4rem)] text-paper">
              A bias for{" "}
              <span className="italic text-signal">evidence.</span>
            </h2>
          </Reveal>
          <div className="border-t border-line">
            {workSteps.map((step, index) => (
              <Reveal
                key={step.number}
                delay={index * 0.08}
                className="grid gap-4 border-b border-line py-7 sm:grid-cols-[auto_1fr] sm:gap-8"
              >
                <span className="font-mono text-[0.625rem] tracking-[0.16em] text-signal/70">
                  {step.number}
                </span>
                <div>
                  <h3 className="text-lg font-semibold tracking-[-0.02em] text-paper">
                    {step.title}
                  </h3>
                  <p className="mt-2 max-w-xl text-sm leading-7 text-muted">
                    {step.body}
                  </p>
                </div>
              </Reveal>
            ))}
          </div>
        </div>
      </section>

      <section className="border-t border-line">
        <div className="container-shell section-pad grid gap-12 lg:grid-cols-[0.7fr_1.3fr] lg:gap-24">
          <Reveal>
            <p className="eyebrow">Current focus</p>
            <h2 className="display mt-5 text-[clamp(2.6rem,4.8vw,4.4rem)] text-paper">
              Open loops.
            </h2>
          </Reveal>
          <div>
            {nowItems.map((item, index) => (
              <Reveal
                key={item}
                delay={index * 0.06}
                className="flex items-start gap-5 border-b border-line py-6 first:border-t"
              >
                <span className="mt-1 font-mono text-[0.5625rem] tracking-[0.16em] text-signal/70">
                  0{index + 1}
                </span>
                <p className="text-sm leading-7 text-paper-dim">{item}</p>
              </Reveal>
            ))}
            <Reveal delay={0.2} className="mt-8 flex flex-wrap gap-4">
              <Link
                href="/assistant"
                className="link-underline text-sm text-paper"
              >
                Ask the assistant about my work
                <ArrowUpRight className="size-3.5" aria-hidden="true" />
              </Link>
            </Reveal>
          </div>
        </div>
      </section>
    </div>
  );
}
