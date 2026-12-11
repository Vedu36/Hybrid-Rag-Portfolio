import Link from "next/link";
import { ArrowUpLeft, Terminal } from "lucide-react";
import { requireAdmin } from "@/lib/auth";
import { site } from "@/lib/site";
import { AdminNav } from "@/components/admin/admin-nav";
import { LogoutButton } from "@/components/admin/logout-button";

export default async function AdminLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const session = await requireAdmin();

  return (
    <div className="min-h-dvh bg-ink">
      <header className="sticky top-0 z-40 border-b border-line bg-ink/85 backdrop-blur-xl">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3 md:px-8">
          <div className="flex items-center gap-3">
            <span className="grid size-8 place-items-center rounded-lg border border-signal/30 bg-signal/[0.08] text-signal">
              <Terminal className="size-3.5" aria-hidden="true" />
            </span>
            <div>
              <p className="font-mono text-[0.5rem] uppercase tracking-[0.16em] text-muted">
                {site.name}
              </p>
              <p className="text-xs font-medium text-paper">Operations console</p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <Link
              href="/"
              className="hidden items-center gap-1.5 rounded-lg border border-line px-3 py-2 text-[0.6875rem] text-muted transition-colors hover:border-line-strong hover:text-paper sm:inline-flex"
            >
              <ArrowUpLeft className="size-3.5" aria-hidden="true" />
              View site
            </Link>
            <LogoutButton />
          </div>
        </div>
      </header>

      <div className="mx-auto grid max-w-7xl gap-8 px-4 py-6 md:px-8 lg:grid-cols-[13rem_1fr] lg:py-10">
        <aside>
          <AdminNav />
          <div className="mt-6 hidden rounded-xl border border-line bg-white/[0.015] p-4 lg:block">
            <p className="font-mono text-[0.5rem] uppercase tracking-[0.16em] text-muted">
              Session
            </p>
            <p className="mt-2 text-[0.6875rem] leading-5 text-paper-dim">
              Signed, HttpOnly, SameSite=Strict.
            </p>
            <p className="mt-2 font-mono text-[0.5rem] uppercase tracking-[0.08em] text-muted">
              Expires{" "}
              {new Intl.DateTimeFormat("en", {
                hour: "numeric",
                minute: "2-digit",
                timeZoneName: "short",
              }).format(new Date(session.exp * 1000))}
            </p>
          </div>
        </aside>

        <main className="min-w-0">{children}</main>
      </div>
    </div>
  );
}
