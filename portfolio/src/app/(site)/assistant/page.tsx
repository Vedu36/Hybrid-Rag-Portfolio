import type { Metadata } from "next";
import { KeyRound, Layers, Server, Sparkles } from "lucide-react";
import { getBackendStatus } from "@/lib/api/server";
import { site } from "@/lib/site";
import { Reveal } from "@/components/ui/reveal";
import { AssistantChat } from "@/components/assistant/assistant-chat";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "AI Assistant",
  description: `Ask ${site.name}'s portfolio assistant about projects, retrieval systems, agents, MCP tooling, and experience.`,
  alternates: { canonical: "/assistant" },
};

const suggestions = [
  "What kind of AI systems does Vedant build?",
  "Walk me through the CRM SQL Copilot.",
  "How does Vedant approach evaluation and safety?",
  "Which project best shows agentic tool use?",
];

const facts = [
  {
    icon: Layers,
    title: "Portfolio-grounded",
    body: "The FastAPI service retrieves from the same project, experience, and skill content used by the rest of this site.",
  },
  {
    icon: Server,
    title: "Real streaming",
    body: "Responses stream through the AI backend to a configured Ollama or OpenAI-compatible endpoint. There is no canned reply path.",
  },
  {
    icon: KeyRound,
    title: "Bounded by design",
    body: "Input length, message count, and request rates are limited. The backend keeps short-lived in-memory context and no tools.",
  },
];

export default async function AssistantPage() {
  const status = await getBackendStatus();

  return (
    <div className="pb-8">
      <section className="relative overflow-hidden pt-36 md:pt-44">
        <div
          className="pointer-events-none absolute right-1/4 top-0 size-[36rem] rounded-full opacity-30 blur-3xl"
          style={{
            background:
              "radial-gradient(circle, rgba(217,255,99,0.16), transparent 68%)",
          }}
          aria-hidden="true"
        />
        <div className="container-shell relative">
          <Reveal>
            <p className="eyebrow">AI assistant</p>
          </Reveal>
          <div className="mt-7 grid gap-8 lg:grid-cols-[1.15fr_0.85fr] lg:items-end">
            <Reveal delay={0.05}>
              <h1 className="display max-w-4xl text-[clamp(3.2rem,7.5vw,7rem)] text-paper">
                Ask the work,{" "}
                <span className="italic text-signal">not the hype.</span>
              </h1>
            </Reveal>
            <Reveal delay={0.14}>
              <p className="max-w-md text-pretty text-sm leading-7 text-muted md:text-base">
                A dedicated interface for interrogating the portfolio. It knows
                the projects, the trade-offs, and the boundaries. If a detail is
                not in the source material, it should say so.
              </p>
              <div className="mt-6 inline-flex items-center gap-2 rounded-full border border-line bg-white/[0.025] px-3 py-1.5 font-mono text-[0.5rem] uppercase tracking-[0.12em] text-muted">
                <Sparkles className="size-3 text-signal" aria-hidden="true" />
                {status.reachable
                  ? `${status.provider} / ${status.model}`
                  : "AI backend offline"}
                <span className="text-line-strong">|</span>
                {status.reachable
                  ? status.isLocal
                    ? "local"
                    : "hosted"
                  : "unavailable"}
              </div>
            </Reveal>
          </div>
        </div>
      </section>

      <section className="container-shell section-pad">
        <div className="grid gap-8 lg:grid-cols-[0.62fr_1.38fr] lg:gap-10">
          <Reveal className="order-2 lg:order-1">
            <div className="rounded-2xl border border-line bg-white/[0.015] p-6 lg:sticky lg:top-28">
              <p className="font-mono text-[0.5625rem] uppercase tracking-[0.16em] text-muted">
                Ground rules
              </p>
              <div className="mt-5 space-y-5">
                {facts.map((fact) => {
                  const Icon = fact.icon;
                  return (
                    <div key={fact.title} className="flex gap-3">
                      <span className="mt-0.5 grid size-7 shrink-0 place-items-center rounded-lg border border-line text-signal/80">
                        <Icon className="size-3.5" aria-hidden="true" />
                      </span>
                      <div>
                        <h2 className="text-xs font-semibold text-paper">
                          {fact.title}
                        </h2>
                        <p className="mt-1 text-[0.6875rem] leading-5 text-muted">
                          {fact.body}
                        </p>
                      </div>
                    </div>
                  );
                })}
              </div>

              <div className="mt-6 border-t border-line pt-5">
                <p className="font-mono text-[0.5625rem] uppercase tracking-[0.16em] text-muted">
                  Suggested
                </p>
                <div className="mt-3 flex flex-col gap-2">
                  {suggestions.map((suggestion) => (
                    <span
                      key={suggestion}
                      className="rounded-lg border border-line/70 bg-ink px-3 py-2 text-[0.6875rem] leading-5 text-paper-dim"
                    >
                      “{suggestion}”
                    </span>
                  ))}
                </div>
              </div>

              <p className="mt-6 border-t border-line pt-5 text-[0.625rem] leading-5 text-muted">
                Messages are sent to the portfolio AI backend and the configured
                model provider. The backend keeps a short-lived in-memory
                conversation context; it does not persist chat to disk. Avoid
                sharing sensitive information.
              </p>
            </div>
          </Reveal>

          <Reveal delay={0.1} className="order-1 lg:order-2">
            <AssistantChat status={status} suggestions={suggestions} />
          </Reveal>
        </div>
      </section>

      <section className="container-shell border-t border-line py-10">
        <div className="grid gap-6 md:grid-cols-3">
          {[
            {
              value: "Streaming",
              label: "Token-by-token response path",
            },
            {
              value: "No tools",
              label: "Read-only knowledge boundary",
            },
            {
              value: "Fail visible",
              label: "Provider errors are shown, not faked",
            },
          ].map((item) => (
            <div key={item.label}>
              <p className="text-sm font-medium text-paper">{item.value}</p>
              <p className="mt-1 font-mono text-[0.5625rem] uppercase tracking-[0.1em] text-muted">
                {item.label}
              </p>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
