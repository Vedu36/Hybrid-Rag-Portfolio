import type { Metadata } from "next";
import { ArrowUpRight, Check } from "lucide-react";
import { experience, site } from "@/lib/site";
import { ActionLink } from "@/components/ui/action-link";
import { Reveal, Stagger, StaggerItem } from "@/components/ui/reveal";

export const metadata: Metadata = {
  title: "Experience",
  description: `Experience and working approach of ${site.name}, an AI engineer building retrieval, agentic, and production AI systems.`,
  alternates: { canonical: "/experience" },
};

const ownership = [
  "Turning ambiguous AI requirements into scoped technical designs.",
  "Building the retrieval, orchestration, API, and interface layers together.",
  "Defining failure modes before adding model complexity.",
  "Reviewing data boundaries, permissions, and operational behavior.",
  "Writing down trade-offs so the next engineer inherits context, not folklore.",
];

const loop = [
  {
    step: "Observe",
    body: "Find the real failure mode in the current workflow, not the demo version of it.",
  },
  {
    step: "Model",
    body: "Sketch the system boundary: what the model owns, what code owns, and what a human must approve.",
  },
  {
    step: "Build",
    body: "Ship the narrowest end-to-end slice with observability and a useful feedback signal.",
  },
  {
    step: "Measure",
    body: "Compare against a baseline. Keep the evaluation honest enough to say no to a regression.",
  },
];

export default function ExperiencePage() {
  return (
    <div className="pb-8">
      <section className="relative overflow-hidden pt-36 md:pt-44">
        <div
          className="pointer-events-none absolute left-1/3 top-0 size-[36rem] rounded-full opacity-35 blur-3xl"
          style={{
            background:
              "radial-gradient(circle, rgba(159,180,255,0.14), transparent 68%)",
          }}
          aria-hidden="true"
        />
        <div className="container-shell relative">
          <Reveal>
            <p className="eyebrow">Experience</p>
          </Reveal>
          <div className="mt-7 grid gap-10 lg:grid-cols-[1.15fr_0.85fr] lg:items-end">
            <Reveal delay={0.06}>
              <h1 className="display max-w-4xl text-[clamp(3.4rem,8vw,7.5rem)] text-paper">
                Experience is{" "}
                <span className="italic text-signal">a loop.</span>
              </h1>
            </Reveal>
            <Reveal delay={0.14}>
              <p className="max-w-md text-pretty text-sm leading-7 text-muted md:text-base">
                Model behavior changes. Requirements move. The durable skill is
                the loop: observe, model, build, measure, and keep the system
                legible while it evolves.
              </p>
              <div className="mt-7 flex flex-wrap gap-3">
                <ActionLink href="/api/resume" external download>
                  Download resume
                </ActionLink>
                <ActionLink href="/projects" variant="secondary">
                  See the work
                </ActionLink>
              </div>
            </Reveal>
          </div>
        </div>
      </section>

      <section className="container-shell section-pad">
        <div className="border-t border-line">
          {experience.map((role, index) => (
            <Reveal
              key={`${role.company}-${role.role}`}
              delay={index * 0.08}
              className="grid gap-8 border-b border-line py-10 md:grid-cols-[0.38fr_1fr] md:gap-14 md:py-14"
            >
              <div>
                <p className="font-mono text-[0.625rem] uppercase tracking-[0.16em] text-muted">
                  {role.period}
                </p>
                {role.current ? (
                  <span className="mt-4 inline-flex items-center gap-2 rounded-full border border-signal/25 bg-signal/[0.06] px-2.5 py-1 font-mono text-[0.5rem] uppercase tracking-[0.1em] text-signal">
                    <span className="signal-dot !size-1" />
                    Current
                  </span>
                ) : null}
                <p className="mt-4 font-mono text-[0.5625rem] uppercase tracking-[0.12em] text-muted/70">
                  {role.location}
                </p>
              </div>

              <div>
                <h2 className="text-2xl font-semibold tracking-[-0.035em] text-paper md:text-4xl">
                  {role.role}
                </h2>
                <p className="mt-2 text-sm text-signal/80">{role.company}</p>
                <p className="mt-5 max-w-2xl text-pretty text-sm leading-7 text-muted">
                  {role.summary}
                </p>

                <ul className="mt-7 grid gap-2.5">
                  {role.responsibilities.map((item) => (
                    <li
                      key={item}
                      className="flex items-start gap-3 text-[0.8125rem] leading-6 text-paper-dim"
                    >
                      <Check
                        className="mt-1 size-3.5 shrink-0 text-signal/70"
                        aria-hidden="true"
                      />
                      {item}
                    </li>
                  ))}
                </ul>

                <div className="mt-7 flex flex-wrap gap-2">
                  {role.stack.map((item) => (
                    <span
                      key={item}
                      className="rounded-full border border-line px-2.5 py-1 font-mono text-[0.5rem] uppercase tracking-[0.1em] text-paper-dim"
                    >
                      {item}
                    </span>
                  ))}
                </div>
              </div>
            </Reveal>
          ))}
        </div>
      </section>

      <section className="border-y border-line bg-white/[0.015]">
        <div className="container-shell section-pad grid gap-14 lg:grid-cols-[0.8fr_1.2fr] lg:gap-20">
          <Reveal>
            <p className="eyebrow">What I own</p>
            <h2 className="display mt-5 text-[clamp(2.8rem,5.2vw,4.8rem)] text-paper">
              End to end,{" "}
              <span className="italic text-signal">not hand-off.</span>
            </h2>
            <p className="mt-5 max-w-sm text-sm leading-7 text-muted">
              The best AI work happens when the person closest to the model also
              understands the contract, the interface, and the operational
              reality.
            </p>
          </Reveal>
          <Stagger className="border-t border-line">
            {ownership.map((item, index) => (
              <StaggerItem
                key={item}
                className="flex items-start gap-5 border-b border-line py-5"
              >
                <span className="mt-1 font-mono text-[0.5625rem] tracking-[0.16em] text-signal/70">
                  0{index + 1}
                </span>
                <p className="text-sm leading-7 text-paper-dim">{item}</p>
              </StaggerItem>
            ))}
          </Stagger>
        </div>
      </section>

      <section className="container-shell section-pad">
        <Reveal>
          <p className="eyebrow">The loop</p>
          <h2 className="display mt-5 max-w-3xl text-[clamp(2.8rem,5.2vw,4.8rem)] text-paper">
            Four steps I do not{" "}
            <span className="italic text-signal">skip.</span>
          </h2>
        </Reveal>

        <Stagger className="mt-12 grid gap-px overflow-hidden rounded-2xl border border-line bg-line md:grid-cols-2 lg:grid-cols-4">
          {loop.map((item, index) => (
            <StaggerItem
              key={item.step}
              className="group bg-ink p-6 transition-colors hover:bg-ink-card md:p-7"
            >
              <span className="font-mono text-[0.5625rem] tracking-[0.16em] text-signal/70">
                0{index + 1}
              </span>
              <h3 className="mt-6 text-lg font-semibold tracking-[-0.02em] text-paper">
                {item.step}
              </h3>
              <p className="mt-2 text-xs leading-6 text-muted">{item.body}</p>
            </StaggerItem>
          ))}
        </Stagger>

        <Reveal delay={0.12} className="mt-10">
          <a
            href={site.githubUrl}
            target="_blank"
            rel="noreferrer noopener"
            className="group inline-flex items-center gap-3 text-sm text-paper-dim transition-colors hover:text-signal"
          >
            Inspect the public work on GitHub
            <ArrowUpRight
              className="size-3.5 transition-transform group-hover:-translate-y-0.5 group-hover:translate-x-0.5"
              aria-hidden="true"
            />
          </a>
        </Reveal>
      </section>
    </div>
  );
}
