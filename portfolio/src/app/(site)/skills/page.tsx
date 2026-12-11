import type { Metadata } from "next";
import { ArrowUpRight } from "lucide-react";
import { site, skillGroups } from "@/lib/site";
import { ActionLink } from "@/components/ui/action-link";
import { Reveal } from "@/components/ui/reveal";
import { SkillExplorer } from "@/components/skills/skill-explorer";

export const metadata: Metadata = {
  title: "Skills",
  description: `Capabilities of ${site.name} across AI systems, software engineering, data, and product craft.`,
  alternates: { canonical: "/skills" },
};

const toolchain = [
  {
    label: "Language",
    value: "Python, TypeScript, SQL, JavaScript",
  },
  {
    label: "AI",
    value: "LangGraph, LangChain, Ollama, Groq, FAISS, sentence-transformers",
  },
  {
    label: "Web",
    value: "Next.js, React, Tailwind CSS, FastAPI, REST",
  },
  {
    label: "ML",
    value: "PyTorch, scikit-learn, pandas, Optuna, VGG19",
  },
  {
    label: "Craft",
    value: "uv, Ruff, pytest, Git, Docker, MCP, accessibility, performance",
  },
];

const boundaries = [
  "I do not treat a fluent answer as evidence of correctness.",
  "I do not hide model uncertainty behind a confident interface.",
  "I do not give an agent access without a policy boundary.",
  "I do not ship an evaluation that cannot fail.",
];

export default function SkillsPage() {
  return (
    <div className="pb-8">
      <section className="relative overflow-hidden pt-36 md:pt-44">
        <div
          className="pointer-events-none absolute right-0 top-10 size-[34rem] rounded-full opacity-30 blur-3xl"
          style={{
            background:
              "radial-gradient(circle, rgba(217,255,99,0.16), transparent 70%)",
          }}
          aria-hidden="true"
        />
        <div className="container-shell relative">
          <Reveal>
            <p className="eyebrow">Skills</p>
          </Reveal>
          <div className="mt-7 grid gap-10 lg:grid-cols-[1.15fr_0.85fr] lg:items-end">
            <Reveal delay={0.06}>
              <h1 className="display max-w-4xl text-[clamp(3.4rem,8vw,7.5rem)] text-paper">
                Depth where it{" "}
                <span className="italic text-signal">compounds.</span>
              </h1>
            </Reveal>
            <Reveal delay={0.14}>
              <p className="max-w-md text-pretty text-sm leading-7 text-muted md:text-base">
                I am not interested in tools as collectibles. These are the
                capabilities I use to reduce uncertainty, make behavior visible,
                and get an AI system into a state where people can rely on it.
              </p>
              <div className="mt-7">
                <ActionLink href="/projects" variant="secondary">
                  See them applied
                </ActionLink>
              </div>
            </Reveal>
          </div>
        </div>
      </section>

      <section className="container-shell section-pad">
        <Reveal>
          <div className="flex items-center justify-between border-b border-line pb-5">
            <p className="font-mono text-[0.625rem] uppercase tracking-[0.16em] text-muted">
              Capability map
            </p>
            <p className="font-mono text-[0.5625rem] uppercase tracking-[0.12em] text-muted">
              Select a group
            </p>
          </div>
        </Reveal>
        <Reveal delay={0.08} className="mt-8">
          <SkillExplorer groups={skillGroups} />
        </Reveal>
      </section>

      <section className="border-y border-line bg-white/[0.015]">
        <div className="container-shell section-pad grid gap-14 lg:grid-cols-[0.8fr_1.2fr] lg:gap-20">
          <Reveal>
            <p className="eyebrow">Toolchain</p>
            <h2 className="display mt-5 text-[clamp(2.8rem,5.2vw,4.8rem)] text-paper">
              Tools are{" "}
              <span className="italic text-signal">means.</span>
            </h2>
            <p className="mt-5 max-w-sm text-sm leading-7 text-muted">
              The stack changes with the problem. The standard stays fixed:
              typed boundaries, reproducible local setup, and a test that can
              tell me when I am wrong.
            </p>
          </Reveal>

          <dl className="border-t border-line">
            {toolchain.map((row, index) => (
              <Reveal
                key={row.label}
                delay={index * 0.05}
                className="grid gap-2 border-b border-line py-5 sm:grid-cols-[0.3fr_1fr] sm:gap-8"
              >
                <dt className="font-mono text-[0.5625rem] uppercase tracking-[0.16em] text-signal/70">
                  {row.label}
                </dt>
                <dd className="text-sm leading-6 text-paper-dim">{row.value}</dd>
              </Reveal>
            ))}
          </dl>
        </div>
      </section>

      <section className="container-shell section-pad grid gap-14 lg:grid-cols-[0.8fr_1.2fr] lg:gap-20">
        <Reveal>
          <p className="eyebrow">Boundaries</p>
          <h2 className="display mt-5 text-[clamp(2.8rem,5.2vw,4.8rem)] text-paper">
            What I do{" "}
            <span className="italic text-signal">not</span> do.
          </h2>
          <p className="mt-5 max-w-sm text-sm leading-7 text-muted">
            A capability list is more useful when it includes the lines that do
            not move.
          </p>
        </Reveal>
        <div className="border-t border-line">
          {boundaries.map((item, index) => (
            <Reveal
              key={item}
              delay={index * 0.05}
              className="flex items-start gap-5 border-b border-line py-6"
            >
              <span className="mt-1 font-mono text-[0.5625rem] tracking-[0.16em] text-ember/80">
                0{index + 1}
              </span>
              <p className="text-sm leading-7 text-paper-dim">{item}</p>
            </Reveal>
          ))}
          <Reveal delay={0.24} className="mt-8">
            <a
              href={site.githubUrl}
              target="_blank"
              rel="noreferrer noopener"
              className="group inline-flex items-center gap-3 text-sm text-paper-dim transition-colors hover:text-signal"
            >
              Read the code behind the claims
              <ArrowUpRight
                className="size-3.5 transition-transform group-hover:-translate-y-0.5 group-hover:translate-x-0.5"
                aria-hidden="true"
              />
            </a>
          </Reveal>
        </div>
      </section>
    </div>
  );
}
