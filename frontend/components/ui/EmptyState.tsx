import React from "react";
import { Inbox } from "lucide-react";
import { cn } from "@/lib/utils/cn";

export interface EmptyStateProps {
  title: string;
  description: string;
  icon?: React.ReactNode;
  action?: React.ReactNode;
  className?: string;
}

export function EmptyState({
  title,
  description,
  icon,
  action,
  className,
}: EmptyStateProps) {
  return (
    <div
      className={cn(
        "flex flex-col items-center justify-center rounded-[var(--ph-radius-lg)] border border-dashed border-[var(--ph-color-border)] bg-[var(--ph-color-surface-white)] px-6 py-10 text-center",
        className,
      )}
    >
      <div className="mb-3 flex h-11 w-11 items-center justify-center rounded-full bg-[var(--ph-color-pearl)] text-[var(--ph-color-slate-blue)]">
        {icon ?? <Inbox className="h-5 w-5" aria-hidden="true" />}
      </div>
      <h3 className="font-[family-name:var(--ph-font-display)] text-[length:var(--ph-type-h4)] font-semibold text-[var(--ph-color-midnight-navy)]">
        {title}
      </h3>
      <p className="mt-1.5 max-w-md text-[14px] text-[var(--ph-color-text-secondary)]">
        {description}
      </p>
      {action && <div className="mt-5">{action}</div>}
    </div>
  );
}
