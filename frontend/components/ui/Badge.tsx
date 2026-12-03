import React from "react";
import { cn } from "@/lib/utils/cn";

export type BadgeVariant =
  | "neutral"
  | "navy"
  | "slate"
  | "gold-accent"
  | "success"
  | "warning"
  | "error"
  | "info";

export interface BadgeProps extends React.HTMLAttributes<HTMLSpanElement> {
  variant?: BadgeVariant;
}

const BADGE_CLASSES: Record<BadgeVariant, string> = {
  neutral:
    "bg-[var(--ph-color-surface-muted)] text-[var(--ph-color-text-primary)] border-[var(--ph-color-border)]",
  navy: "bg-[var(--ph-color-midnight-navy)] text-[var(--ph-color-surface-white)] border-transparent",
  slate: "bg-[var(--ph-color-slate-blue)] text-[var(--ph-color-surface-white)] border-transparent",
  // Restrained gold accent: high-contrast dark navy text on subtle warm pearl + gold border (never gold text on white)
  "gold-accent":
    "bg-[var(--ph-color-pearl)] text-[var(--ph-color-midnight-navy)] border-[var(--ph-color-soft-gold)]",
  success:
    "bg-[var(--ph-ui-success-bg)] text-[var(--ph-ui-success-text)] border-[var(--ph-ui-success-border)]",
  warning:
    "bg-[var(--ph-ui-warning-bg)] text-[var(--ph-ui-warning-text)] border-[var(--ph-ui-warning-border)]",
  error:
    "bg-[var(--ph-ui-error-bg)] text-[var(--ph-ui-error-text)] border-[var(--ph-ui-error-border)]",
  info: "bg-[var(--ph-ui-info-bg)] text-[var(--ph-ui-info-text)] border-[var(--ph-ui-info-border)]",
};

export function Badge({
  variant = "neutral",
  className,
  children,
  ...props
}: BadgeProps) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-[var(--ph-radius-sm)] border px-2.5 py-0.5 text-xs font-semibold leading-5",
        BADGE_CLASSES[variant],
        className,
      )}
      {...props}
    >
      {children}
    </span>
  );
}
