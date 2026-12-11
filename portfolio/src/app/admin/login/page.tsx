import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";
import { ArrowLeft, Terminal } from "lucide-react";
import { getAdminSession } from "@/lib/auth";
import { isAdminConfigured } from "@/lib/session";
import { site } from "@/lib/site";
import { LoginForm } from "@/components/admin/login-form";

export const metadata: Metadata = {
  title: "Operations login",
  robots: { index: false, follow: false },
};

export default async function AdminLoginPage({
  searchParams,
}: {
  searchParams: Promise<{ next?: string }>;
}) {
  const [session, params] = await Promise.all([
    getAdminSession(),
    searchParams,
  ]);

  if (session) redirect("/admin");

  const nextPath =
    params.next?.startsWith("/admin") &&
    !params.next.startsWith("/admin/login")
      ? params.next
      : "/admin";

  return (
    <div className="relative min-h-dvh overflow-hidden bg-ink">
      <div
        className="pointer-events-none absolute inset-0 opacity-[0.16]"
        style={{
          backgroundImage:
            "linear-gradient(rgba(242,242,233,0.08) 1px, transparent 1px), linear-gradient(90deg, rgba(242,242,233,0.08) 1px, transparent 1px)",
          backgroundSize: "64px 64px",
          maskImage:
            "radial-gradient(circle at 50% 35%, black, transparent 72%)",
        }}
        aria-hidden="true"
      />
      <div
        className="pointer-events-none absolute left-1/2 top-0 size-[42rem] -translate-x-1/2 rounded-full opacity-35 blur-3xl"
        style={{
          background:
            "radial-gradient(circle, rgba(217,255,99,0.18), transparent 68%)",
        }}
        aria-hidden="true"
      />

      <main className="relative flex min-h-dvh flex-col items-center justify-center px-4 py-16">
        <Link
          href="/"
          className="absolute left-4 top-5 inline-flex items-center gap-2 font-mono text-[0.5625rem] uppercase tracking-[0.14em] text-muted transition-colors hover:text-paper md:left-8 md:top-7"
        >
          <ArrowLeft className="size-3" aria-hidden="true" />
          Back to site
        </Link>

        <div className="w-full max-w-md">
          <div className="mb-8 flex flex-col items-center text-center">
            <span className="grid size-12 place-items-center rounded-2xl border border-signal/30 bg-signal/[0.08] text-signal">
              <Terminal className="size-5" aria-hidden="true" />
            </span>
            <p className="mt-5 font-mono text-[0.5625rem] uppercase tracking-[0.2em] text-muted">
              {site.name} / Operations
            </p>
            <h1 className="display mt-3 text-5xl text-paper">
              Protected{" "}
              <span className="italic text-signal">console.</span>
            </h1>
            <p className="mt-3 max-w-sm text-xs leading-6 text-muted">
              Session-gated access to integration diagnostics, content
              inventory, cache controls, and deployment status.
            </p>
          </div>

          <div className="rounded-2xl border border-line bg-ink-card/70 p-6 shadow-2xl shadow-black/40 backdrop-blur-xl md:p-7">
            <div className="flex items-center justify-between border-b border-line pb-4">
              <span className="font-mono text-[0.5625rem] uppercase tracking-[0.16em] text-muted">
                Authentication
              </span>
              <span className="inline-flex items-center gap-1.5 font-mono text-[0.5rem] uppercase tracking-[0.1em] text-muted">
                <span
                  className={`size-1.5 rounded-full ${
                    isAdminConfigured() ? "bg-signal" : "bg-ember"
                  }`}
                />
                {isAdminConfigured() ? "Configured" : "Not configured"}
              </span>
            </div>
            <LoginForm
              configured={isAdminConfigured()}
              nextPath={nextPath}
            />
          </div>

          <p className="mt-5 text-center font-mono text-[0.5rem] uppercase tracking-[0.12em] text-muted/70">
            HttpOnly · SameSite=Strict · signed session
          </p>
        </div>
      </main>
    </div>
  );
}
