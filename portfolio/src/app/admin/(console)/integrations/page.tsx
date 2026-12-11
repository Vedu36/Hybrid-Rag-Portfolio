import type { Metadata } from "next";
import { Bot, Database, Server, ShieldCheck } from "lucide-react";
import { getBackendStatus, getRagStatus } from "@/lib/api/server";
import { Github } from "@/components/ui/icons";
import { getGitHubSnapshot } from "@/lib/github";
import { isAdminConfigured } from "@/lib/session";
import { site } from "@/lib/site";
import { OperationsPanel } from "@/components/admin/operations-panel";
import { RagPanel } from "@/components/admin/rag-panel";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Integrations",
  robots: { index: false, follow: false },
};

export default async function AdminIntegrationsPage() {
  const [aiStatus, github, ragStatus] = await Promise.all([
    getBackendStatus(),
    getGitHubSnapshot(),
    getRagStatus(),
  ]);

  const rows = [
    {
      icon: Bot,
      title: "AI backend",
      status: aiStatus.reachable
        ? aiStatus.contentLoaded
          ? "Connected"
          : "Degraded"
        : "Unavailable",
      details: [
        ["Service", aiStatus.backendHost],
        ["Reachable", aiStatus.reachable ? "Yes" : "No"],
        ["Provider", aiStatus.provider],
        ["Model", aiStatus.model],
        ["Provider endpoint", aiStatus.host],
        ["Content", aiStatus.contentLoaded ? "Loaded" : "Missing"],
        [
          "Service token",
          process.env.AI_BACKEND_TOKEN ? "Set (server)" : "Not set",
        ],
      ],
    },
    {
      icon: Database,
      title: "Hybrid RAG",
      status: ragStatus
        ? ragStatus.configured
          ? ragStatus.reachable
            ? "Connected"
            : "Degraded"
          : "Disabled"
        : "Unavailable",
      details: [
        ["Database", ragStatus?.databaseHost ?? "—"],
        ["Reachable", ragStatus?.reachable ? "Yes" : "No"],
        ["Embeddings", ragStatus?.embeddingModel ?? "—"],
        ["Dimensions", String(ragStatus?.embeddingDimensions ?? "—")],
        ["Documents", String(ragStatus?.documents ?? 0)],
        ["Chunks", String(ragStatus?.chunks ?? 0)],
        [
          "SUPABASE_DB_URL",
          process.env.SUPABASE_DB_URL ? "Set (backend)" : "Backend env only",
        ],
      ],
    },
    {
      icon: Github,
      title: "GitHub",
      status: github.ok ? "Connected" : "Unavailable",
      details: [
        ["Username", `@${site.githubUsername}`],
        ["Token", process.env.GITHUB_TOKEN ? "Set (server)" : "Not set"],
        ["Repositories", String(github.repos.length)],
        ["Public repos", String(github.profile?.publicRepos ?? "—")],
        ["Cache", "Tagged · 1 hour"],
      ],
    },
    {
      icon: ShieldCheck,
      title: "Admin session",
      status: isAdminConfigured() ? "Protected" : "Not configured",
      details: [
        ["Password", process.env.ADMIN_PASSWORD ? "Set" : "Missing"],
        ["Secret", process.env.AUTH_SECRET ? "Set" : "Missing"],
        ["Cookie", "HttpOnly · SameSite=Strict"],
        ["Lifetime", "8 hours"],
        ["Login limit", "5 attempts / 10 minutes"],
      ],
    },
    {
      icon: Server,
      title: "Deployment",
      status: process.env.VERCEL ? "Vercel" : "Local",
      details: [
        ["Environment", process.env.VERCEL_ENV ?? process.env.NODE_ENV ?? "—"],
        ["Region", process.env.VERCEL_REGION ?? "local"],
        ["Runtime", "Node.js"],
        ["AI backend", process.env.AI_BACKEND_URL ?? "local default"],
        ["Cache", "On-demand revalidation"],
      ],
    },
  ];

  return (
    <div className="space-y-6">
      <div>
        <p className="font-mono text-[0.5625rem] uppercase tracking-[0.16em] text-signal/80">
          Integrations
        </p>
        <h1 className="mt-3 text-3xl font-semibold tracking-[-0.04em] text-paper md:text-4xl">
          External boundaries.
        </h1>
        <p className="mt-2 max-w-xl text-sm leading-6 text-muted">
          What this deployment talks to, what it exposes, and how to verify it.
          Secret values are never rendered.
        </p>
      </div>

      <OperationsPanel />

      <RagPanel initialStatus={ragStatus} />

      <div className="grid gap-4 lg:grid-cols-2">
        {rows.map((row) => {
          const Icon = row.icon;
          return (
            <section
              key={row.title}
              className="rounded-xl border border-line bg-ink-card/50"
            >
              <div className="flex items-center justify-between border-b border-line px-5 py-4">
                <div className="flex items-center gap-2">
                  <Icon className="size-4 text-signal/80" aria-hidden="true" />
                  <h2 className="text-sm font-semibold text-paper">
                    {row.title}
                  </h2>
                </div>
                <span className="font-mono text-[0.5rem] uppercase tracking-[0.1em] text-muted">
                  {row.status}
                </span>
              </div>
              <dl className="divide-y divide-line">
                {row.details.map(([label, value]) => (
                  <div
                    key={label}
                    className="flex items-center justify-between gap-4 px-5 py-2.5"
                  >
                    <dt className="font-mono text-[0.5rem] uppercase tracking-[0.1em] text-muted">
                      {label}
                    </dt>
                    <dd className="break-all text-right text-[0.6875rem] text-paper-dim">
                      {value}
                    </dd>
                  </div>
                ))}
              </dl>
            </section>
          );
        })}
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <section className="rounded-xl border border-line bg-ink-card/50 p-5">
          <h2 className="text-sm font-semibold text-paper">
            Local AI backend
          </h2>
          <p className="mt-2 text-xs leading-6 text-muted">
            The default deployment runs the Python service beside the site and
            talks to a local Ollama server.
          </p>
          <pre className="mt-4 overflow-x-auto rounded-lg border border-line bg-black/40 p-3 font-mono text-[0.625rem] leading-6 text-paper-dim">
{`cd backend
cp .env.example .env
uv sync
uv run uvicorn portfolio_ai.main:app --reload --port 8000

# backend/.env
AI_PROVIDER=ollama
AI_BASE_URL=http://127.0.0.1:11434
AI_MODEL=llama3.2
SERVICE_TOKEN=long-random-token`}
          </pre>
        </section>

        <section className="rounded-xl border border-line bg-ink-card/50 p-5">
          <h2 className="text-sm font-semibold text-paper">
            Hosted backend + provider
          </h2>
          <p className="mt-2 text-xs leading-6 text-muted">
            Deploy the FastAPI service independently, then point the site at it.
            Provider keys stay on the backend, never in Vercel.
          </p>
          <pre className="mt-4 overflow-x-auto rounded-lg border border-line bg-black/40 p-3 font-mono text-[0.625rem] leading-6 text-paper-dim">
{`# backend service
AI_PROVIDER=openai
AI_BASE_URL=https://your-provider.example/v1
AI_MODEL=your-model
AI_API_KEY=server-only-key
SERVICE_TOKEN=long-random-token

# Vercel
AI_BACKEND_URL=https://your-ai-backend.example
AI_BACKEND_TOKEN=long-random-token`}
          </pre>
        </section>
      </div>

      <div className="rounded-xl border border-line bg-white/[0.015] p-5">
        <p className="font-mono text-[0.5rem] uppercase tracking-[0.14em] text-muted">
          Vercel checklist
        </p>
        <ul className="mt-3 grid gap-2 text-xs leading-6 text-paper-dim sm:grid-cols-2">
          <li>✓ Set NEXT_PUBLIC_SITE_URL to the production URL.</li>
          <li>✓ Set ADMIN_PASSWORD and a 32+ character AUTH_SECRET.</li>
          <li>✓ Deploy the AI backend and set AI_BACKEND_URL.</li>
          <li>✓ Set the same SERVICE_TOKEN / AI_BACKEND_TOKEN on both.</li>
          <li>✓ Keep AI_API_KEY on the backend only.</li>
          <li>✓ Optionally set GITHUB_TOKEN and contact email.</li>
        </ul>
      </div>
    </div>
  );
}
