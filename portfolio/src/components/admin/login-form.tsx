"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { ArrowRight, Loader2, LockKeyhole } from "lucide-react";

export function LoginForm({
  configured,
  nextPath,
}: {
  configured: boolean;
  nextPath: string;
}) {
  const router = useRouter();
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  const submit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!configured || pending) return;
    setPending(true);
    setError(null);

    try {
      const response = await fetch("/api/admin/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ password }),
      });
      const body = (await response.json().catch(() => null)) as {
        error?: string;
      } | null;

      if (!response.ok) {
        throw new Error(body?.error ?? "Login failed.");
      }

      router.replace(nextPath);
      router.refresh();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Login failed.");
      setPassword("");
    } finally {
      setPending(false);
    }
  };

  return (
    <form onSubmit={submit} className="mt-7 space-y-4">
      <div>
        <label
          htmlFor="admin-password"
          className="font-mono text-[0.5625rem] uppercase tracking-[0.16em] text-muted"
        >
          Admin password
        </label>
        <div className="relative mt-2">
          <LockKeyhole
            className="pointer-events-none absolute left-3.5 top-1/2 size-4 -translate-y-1/2 text-muted"
            aria-hidden="true"
          />
          <input
            id="admin-password"
            type="password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            autoComplete="current-password"
            required
            disabled={!configured || pending}
            placeholder="Enter ADMIN_PASSWORD"
            className="h-12 w-full rounded-xl border border-line bg-ink pl-10 pr-4 text-sm text-paper outline-none transition-colors placeholder:text-muted/60 focus:border-line-strong disabled:opacity-50"
          />
        </div>
      </div>

      {error ? (
        <p
          role="alert"
          className="rounded-lg border border-ember/30 bg-ember/[0.06] px-3 py-2.5 text-xs leading-5 text-ember"
        >
          {error}
        </p>
      ) : null}

      <button
        type="submit"
        disabled={!configured || pending || !password}
        className="group flex h-12 w-full items-center justify-center gap-2 rounded-xl bg-signal font-mono text-xs font-semibold uppercase tracking-[0.12em] text-ink transition-colors hover:bg-[#e5ff8f] disabled:cursor-not-allowed disabled:opacity-35"
      >
        {pending ? (
          <>
            <Loader2 className="size-4 animate-spin" aria-hidden="true" />
            Verifying
          </>
        ) : (
          <>
            Enter console
            <ArrowRight
              className="size-4 transition-transform group-hover:translate-x-0.5"
              aria-hidden="true"
            />
          </>
        )}
      </button>

      {!configured ? (
        <p className="rounded-lg border border-line bg-white/[0.02] px-3 py-3 text-[0.6875rem] leading-5 text-muted">
          Admin access is not configured. Set both{" "}
          <code className="text-paper-dim">ADMIN_PASSWORD</code> and a 32+
          character <code className="text-paper-dim">AUTH_SECRET</code> in the
          environment, then restart the app.
        </p>
      ) : null}
    </form>
  );
}
