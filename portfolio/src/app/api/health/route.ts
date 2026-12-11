import { getBackendHealth } from "@/lib/api/server";
import { isAdminConfigured } from "@/lib/session";
import { site } from "@/lib/site";

export const dynamic = "force-dynamic";

/**
 * Lightweight deployment probe. It reports configuration *state* only, never
 * secret values, and does not call the model provider on every request.
 */
export async function GET() {
  const backend = await getBackendHealth();
  const provider = backend.data?.provider;

  return Response.json(
    {
      ok: true,
      service: `${site.name} portfolio`,
      environment: process.env.VERCEL_ENV ?? process.env.NODE_ENV ?? "unknown",
      region: process.env.VERCEL_REGION ?? "local",
      checks: {
        aiBackend: {
          configured: Boolean(process.env.AI_BACKEND_URL?.trim()),
          reachable: backend.reachable,
          ok: backend.ok,
          latencyMs: backend.latencyMs,
          content: backend.data?.content ?? null,
          error: backend.error ?? null,
        },
        aiProvider: provider
          ? {
              configured: provider.configured,
              provider: provider.provider,
              model: provider.model,
              local: provider.isLocal,
              keyConfigured: provider.keyConfigured,
              contentLoaded: provider.contentLoaded,
            }
          : {
              configured: false,
              provider: "unavailable",
              model: "not connected",
              local: false,
              keyConfigured: false,
              contentLoaded: false,
            },
        githubToken: Boolean(process.env.GITHUB_TOKEN?.trim()),
        admin: { configured: isAdminConfigured() },
      },
      timestamp: new Date().toISOString(),
    },
    {
      headers: {
        "Cache-Control": "no-store, max-age=0",
      },
    },
  );
}
