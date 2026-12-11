import Link from "next/link";
import { ArrowRight, ArrowUpRight } from "lucide-react";
import { cn } from "@/lib/utils";

type Variant = "primary" | "secondary" | "ghost";
type Size = "sm" | "md" | "lg";

const variants: Record<Variant, string> = {
  primary:
    "bg-signal text-ink hover:bg-[#e5ff8f] shadow-[0_0_0_1px_rgba(217,255,99,0.25),0_12px_40px_-16px_rgba(217,255,99,0.45)]",
  secondary:
    "border border-line-strong bg-white/[0.035] text-paper hover:border-paper/30 hover:bg-white/[0.06]",
  ghost: "text-paper-dim hover:text-paper",
};

const sizes: Record<Size, string> = {
  sm: "h-9 px-4 text-[0.6875rem]",
  md: "h-11 px-5 text-xs",
  lg: "h-12 px-6 text-xs",
};

interface ActionLinkProps {
  href: string;
  children: React.ReactNode;
  variant?: Variant;
  size?: Size;
  external?: boolean;
  download?: boolean;
  className?: string;
  arrow?: boolean;
  ariaLabel?: string;
}

export function ActionLink({
  href,
  children,
  variant = "primary",
  size = "md",
  external = false,
  download = false,
  className,
  arrow = true,
  ariaLabel,
}: ActionLinkProps) {
  const classes = cn(
    "group inline-flex shrink-0 items-center justify-center gap-2 rounded-full font-mono font-medium uppercase tracking-[0.1em] transition-all duration-300 focus-visible:outline-signal",
    variants[variant],
    sizes[size],
    className,
  );

  const content = (
    <>
      <span>{children}</span>
      {arrow ? (
        external ? (
          <ArrowUpRight
            aria-hidden="true"
            className="size-3.5 transition-transform duration-300 group-hover:-translate-y-0.5 group-hover:translate-x-0.5"
          />
        ) : (
          <ArrowRight
            aria-hidden="true"
            className="size-3.5 transition-transform duration-300 group-hover:translate-x-1"
          />
        )
      ) : null}
    </>
  );

  if (external || download) {
    return (
      <a
        href={href}
        className={classes}
        aria-label={ariaLabel}
        {...(external ? { target: "_blank", rel: "noreferrer noopener" } : {})}
        {...(download ? { download: "" } : {})}
      >
        {content}
      </a>
    );
  }

  return (
    <Link href={href} className={classes} aria-label={ariaLabel}>
      {content}
    </Link>
  );
}
