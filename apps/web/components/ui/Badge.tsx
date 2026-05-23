import type { ReactNode } from "react";

import { cn } from "../../lib/cn";

type BadgeVariant = "neutral" | "accent" | "success" | "warning" | "danger";

const VARIANT_STYLES: Record<BadgeVariant, string> = {
  neutral: "border-slate-700 bg-slate-900 text-slate-300",
  accent: "border-sky-500/30 bg-sky-500/10 text-sky-300",
  success: "border-emerald-500/30 bg-emerald-500/10 text-emerald-300",
  warning: "border-amber-500/30 bg-amber-500/10 text-amber-300",
  danger: "border-rose-500/30 bg-rose-500/10 text-rose-300",
};

type BadgeProps = {
  children: ReactNode;
  variant?: BadgeVariant;
  className?: string;
};

export function Badge({ children, variant = "neutral", className }: BadgeProps) {
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-full border px-2.5 py-1 text-xs font-medium uppercase tracking-wide",
        VARIANT_STYLES[variant],
        className,
      )}
    >
      {children}
    </span>
  );
}
