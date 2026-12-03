import React from "react";
import { Loader2 } from "lucide-react";
import { cn } from "@/lib/utils/cn";

export interface SpinnerProps {
  size?: "sm" | "md" | "lg";
  label?: string;
  className?: string;
}

const SPINNER_SIZES: Record<NonNullable<SpinnerProps["size"]>, string> = {
  sm: "h-4 w-4",
  md: "h-6 w-6",
  lg: "h-8 w-8",
};

export function Spinner({
  size = "md",
  label = "Loading...",
  className,
}: SpinnerProps) {
  return (
    <span
      role="status"
      aria-live="polite"
      className={cn("inline-flex items-center gap-2", className)}
    >
      <Loader2
        className={cn(
          "animate-spin text-[var(--ph-color-slate-blue)]",
          SPINNER_SIZES[size],
        )}
        aria-hidden="true"
      />
      <span className="sr-only">{label}</span>
    </span>
  );
}

export interface SkeletonProps extends React.HTMLAttributes<HTMLDivElement> {
  rounded?: "sm" | "md" | "lg" | "full";
}

const SKELETON_RADII: Record<NonNullable<SkeletonProps["rounded"]>, string> = {
  sm: "rounded-[var(--ph-radius-sm)]",
  md: "rounded-[var(--ph-radius-md)]",
  lg: "rounded-[var(--ph-radius-lg)]",
  full: "rounded-full",
};

export function Skeleton({
  rounded = "sm",
  className,
  ...props
}: SkeletonProps) {
  return (
    <div
      aria-hidden="true"
      className={cn(
        "animate-pulse bg-[var(--ph-color-surface-muted)]",
        SKELETON_RADII[rounded],
        className,
      )}
      {...props}
    />
  );
}

export interface LoadingStateProps {
  message?: string;
  className?: string;
}

export function LoadingState({
  message = "Loading content...",
  className,
}: LoadingStateProps) {
  return (
    <div
      role="status"
      aria-live="polite"
      className={cn(
        "flex flex-col items-center justify-center gap-3 rounded-[var(--ph-radius-lg)] border border-[var(--ph-color-border)] bg-[var(--ph-color-surface-white)] p-8 text-center",
        className,
      )}
    >
      <Spinner size="lg" label={message} />
      <p className="text-[14px] font-medium text-[var(--ph-color-text-secondary)]">
        {message}
      </p>
    </div>
  );
}
