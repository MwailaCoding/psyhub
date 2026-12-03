import React from "react";
import { cn } from "@/lib/utils/cn";

export interface PublicPageShellProps
  extends React.HTMLAttributes<HTMLDivElement> {
  surface?: "pearl" | "white";
}

/**
 * Top-level page content wrapper for Public Website screens (`PUB-01`–`PUB-13`).
 */
export function PublicPageShell({
  surface = "pearl",
  className,
  children,
  ...props
}: PublicPageShellProps) {
  return (
    <div
      className={cn(
        "w-full",
        surface === "white"
          ? "bg-[var(--ph-color-surface-white)]"
          : "bg-[var(--ph-color-pearl)]",
        "text-[var(--ph-color-text-primary)]",
        className,
      )}
      {...props}
    >
      {children}
    </div>
  );
}
