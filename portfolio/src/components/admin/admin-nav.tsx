"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Activity, Database, LayoutDashboard, Radio } from "lucide-react";
import { cn } from "@/lib/utils";

const items = [
  { href: "/admin", label: "Overview", icon: LayoutDashboard },
  { href: "/admin/ops", label: "Live ops", icon: Radio },
  { href: "/admin/integrations", label: "Integrations", icon: Activity },
  { href: "/admin/content", label: "Content", icon: Database },
];

export function AdminNav() {
  const pathname = usePathname();

  return (
    <nav className="flex gap-1 overflow-x-auto" aria-label="Admin sections">
      {items.map((item) => {
        const active =
          item.href === "/admin"
            ? pathname === "/admin"
            : pathname.startsWith(item.href);
        const Icon = item.icon;
        return (
          <Link
            key={item.href}
            href={item.href}
            aria-current={active ? "page" : undefined}
            className={cn(
              "inline-flex shrink-0 items-center gap-2 rounded-lg px-3 py-2 text-xs transition-colors",
              active
                ? "bg-white/[0.06] text-paper"
                : "text-muted hover:bg-white/[0.03] hover:text-paper-dim",
            )}
          >
            <Icon className="size-3.5" aria-hidden="true" />
            {item.label}
          </Link>
        );
      })}
    </nav>
  );
}
