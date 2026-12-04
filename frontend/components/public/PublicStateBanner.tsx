import React from "react";
import { Alert, type AlertVariant } from "@/components/ui/Alert";
import { EmptyState } from "@/components/ui/EmptyState";
import { ErrorState } from "@/components/ui/ErrorState";
import { LoadingState, Skeleton } from "@/components/ui/Loading";
import { cn } from "@/lib/utils/cn";

export interface PublicStateBannerProps {
  status: "loading" | "empty" | "error" | "notice";
  title?: string;
  message: string;
  noticeVariant?: AlertVariant;
  errorCode?: string;
  correlationId?: string;
  onRetry?: () => void;
  retryLabel?: string;
  action?: React.ReactNode;
  icon?: React.ReactNode;
  className?: string;
}

/**
 * Unified async/feedback state wrapper for public pages (`PUB-04`–`PUB-12`).
 * Reuses `PH-FE-001` LoadingState, EmptyState, ErrorState (preserving `errorCode`
 * and `correlationId`), and Alert primitives.
 */
export function PublicStateBanner({
  status,
  title,
  message,
  noticeVariant = "info",
  errorCode,
  correlationId,
  onRetry,
  retryLabel,
  action,
  icon,
  className,
}: PublicStateBannerProps) {
  if (status === "loading") {
    return <LoadingState message={message} className={className} />;
  }

  if (status === "empty") {
    return (
      <EmptyState
        title={title ?? "No matching results"}
        description={message}
        icon={icon}
        action={action}
        className={className}
      />
    );
  }

  if (status === "error") {
    return (
      <ErrorState
        title={title}
        message={message}
        errorCode={errorCode}
        correlationId={correlationId}
        onRetry={onRetry}
        retryLabel={retryLabel}
        secondaryAction={action}
        className={className}
      />
    );
  }

  return (
    <Alert variant={noticeVariant} title={title} className={className}>
      <div className="flex flex-col gap-3">
        <p>{message}</p>
        {action && <div>{action}</div>}
      </div>
    </Alert>
  );
}

export interface PublicListSkeletonProps {
  layout?: "list" | "grid";
  count?: number;
  className?: string;
}

/**
 * Accessible skeleton loader matching `PUB-04` horizontal cards and `PUB-06` 3-column grid.
 */
export function PublicListSkeleton({
  layout = "list",
  count = 3,
  className,
}: PublicListSkeletonProps) {
  const items = Array.from({ length: count }, (_, idx) => idx);

  if (layout === "grid") {
    return (
      <div
        role="status"
        aria-live="polite"
        aria-label="Loading programmes"
        className={cn(
          "grid grid-cols-1 gap-6 sm:grid-cols-2 lg:grid-cols-3",
          className,
        )}
      >
        {items.map((item) => (
          <div
            key={item}
            className="flex flex-col gap-4 rounded-[var(--ph-radius-lg)] border border-[var(--ph-color-border)] bg-[var(--ph-color-surface-white)] p-4"
          >
            <Skeleton rounded="md" className="aspect-video w-full" />
            <Skeleton className="h-3 w-24" />
            <Skeleton className="h-5 w-4/5" />
            <Skeleton className="h-4 w-full" />
            <Skeleton className="h-4 w-2/3" />
            <div className="mt-auto flex items-center justify-between pt-2">
              <Skeleton className="h-5 w-20" />
              <Skeleton rounded="full" className="h-9 w-32" />
            </div>
          </div>
        ))}
        <span className="sr-only">Loading programmes...</span>
      </div>
    );
  }

  return (
    <div
      role="status"
      aria-live="polite"
      aria-label="Loading professionals"
      className={cn("flex flex-col gap-4", className)}
    >
      {items.map((item) => (
        <div
          key={item}
          className="flex flex-col gap-4 rounded-[var(--ph-radius-lg)] border border-[var(--ph-color-border)] bg-[var(--ph-color-surface-white)] p-5 sm:flex-row sm:items-center"
        >
          <Skeleton rounded="lg" className="h-24 w-24 shrink-0" />
          <div className="flex flex-1 flex-col gap-2.5">
            <Skeleton className="h-5 w-48" />
            <Skeleton className="h-4 w-64" />
            <Skeleton className="h-4 w-full max-w-lg" />
            <div className="flex gap-2 pt-1">
              <Skeleton className="h-6 w-20" />
              <Skeleton className="h-6 w-24" />
            </div>
          </div>
          <Skeleton rounded="full" className="h-10 w-36 shrink-0" />
        </div>
      ))}
      <span className="sr-only">Loading professionals...</span>
    </div>
  );
}
