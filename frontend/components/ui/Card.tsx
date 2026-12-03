import React from "react";
import { cn } from "@/lib/utils/cn";

export type CardSurface = "white" | "pearl" | "muted" | "navy";

export interface CardProps extends React.HTMLAttributes<HTMLDivElement> {
  surface?: CardSurface;
  padding?: "none" | "sm" | "md" | "lg";
  elevated?: boolean;
}

const SURFACE_CLASSES: Record<CardSurface, string> = {
  white:
    "bg-[var(--ph-color-surface-white)] text-[var(--ph-color-text-primary)] border border-[var(--ph-color-border)]",
  pearl:
    "bg-[var(--ph-color-pearl)] text-[var(--ph-color-text-primary)] border border-[var(--ph-color-border)]",
  muted:
    "bg-[var(--ph-color-surface-muted)] text-[var(--ph-color-text-primary)] border border-[var(--ph-color-border)]",
  navy:
    "bg-[var(--ph-color-midnight-navy)] text-[var(--ph-color-surface-white)] border border-transparent",
};

const PADDING_CLASSES: Record<NonNullable<CardProps["padding"]>, string> = {
  none: "p-0",
  sm: "p-4",
  md: "p-6",
  lg: "p-8",
};

export function Card({
  surface = "white",
  padding = "md",
  elevated = false,
  className,
  children,
  ...props
}: CardProps) {
  return (
    <div
      className={cn(
        "rounded-[var(--ph-radius-lg)]",
        SURFACE_CLASSES[surface],
        PADDING_CLASSES[padding],
        elevated && "shadow-[var(--ph-ui-shadow-md)]",
        className,
      )}
      {...props}
    >
      {children}
    </div>
  );
}

export function CardHeader({
  className,
  children,
  ...props
}: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div className={cn("flex flex-col gap-1.5", className)} {...props}>
      {children}
    </div>
  );
}

export function CardTitle({
  className,
  children,
  ...props
}: React.HTMLAttributes<HTMLHeadingElement>) {
  return (
    <h3
      className={cn(
        "font-[family-name:var(--ph-font-display)] text-[length:var(--ph-type-h4)] font-semibold leading-snug text-inherit",
        className,
      )}
      {...props}
    >
      {children}
    </h3>
  );
}

export function CardDescription({
  className,
  children,
  ...props
}: React.HTMLAttributes<HTMLParagraphElement>) {
  return (
    <p
      className={cn(
        "font-[family-name:var(--ph-font-body)] text-[length:var(--ph-type-supporting)] text-[var(--ph-color-text-secondary)]",
        className,
      )}
      {...props}
    >
      {children}
    </p>
  );
}

export function CardContent({
  className,
  children,
  ...props
}: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div className={cn("mt-4", className)} {...props}>
      {children}
    </div>
  );
}

export function CardFooter({
  className,
  children,
  ...props
}: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={cn(
        "mt-5 flex flex-wrap items-center justify-between gap-3 border-t border-[var(--ph-color-border)] pt-4",
        className,
      )}
      {...props}
    >
      {children}
    </div>
  );
}
