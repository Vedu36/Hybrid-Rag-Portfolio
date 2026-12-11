"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { LogOut } from "lucide-react";

export function LogoutButton() {
  const router = useRouter();
  const [pending, setPending] = useState(false);

  const logout = async () => {
    setPending(true);
    try {
      await fetch("/api/admin/logout", { method: "POST" });
      router.replace("/admin/login");
      router.refresh();
    } finally {
      setPending(false);
    }
  };

  return (
    <button
      type="button"
      onClick={logout}
      disabled={pending}
      className="inline-flex items-center gap-2 rounded-lg border border-line px-3 py-2 text-[0.6875rem] text-muted transition-colors hover:border-line-strong hover:text-paper disabled:opacity-50"
    >
      <LogOut className="size-3.5" aria-hidden="true" />
      {pending ? "Signing out" : "Sign out"}
    </button>
  );
}
