"use client";

import React, { useState } from "react";
import { cn } from "@/lib/utils/cn";

export type PublicPortraitSize = "sm" | "md" | "lg" | "xl";

export interface PublicPortraitAvatarProps {
  name: string;
  avatarUrl?: string | null;
  size?: PublicPortraitSize;
  shape?: "rounded" | "circle";
  /** Set true when adjacent visible text already announces the person's name. */
  decorative?: boolean;
  className?: string;
}

const SIZE_CLASSES: Record<PublicPortraitSize, string> = {
  sm: "h-12 w-12 text-[15px]",
  md: "h-16 w-16 text-[18px]",
  lg: "h-24 w-24 text-[24px]",
  xl: "h-40 w-40 sm:h-44 sm:w-44 text-[36px]",
};

export function extractInitials(name: string): string {
  const cleaned = name
    .replace(/\b(dr|mr|mrs|ms|prof)\.?\s+/gi, "")
    .trim();
  const parts = cleaned.split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "PH";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
}

/**
 * Accessible professional portrait avatar (`PUB-04`, `PUB-05`, `PUB-07`).
 * Renders verified backend `avatarUrl` when supplied, otherwise falls back cleanly
 * to a brand-styled initials avatar (zero AI stock portraits per CONFLICT-04).
 */
export function PublicPortraitAvatar({
  name,
  avatarUrl,
  size = "lg",
  shape = "rounded",
  decorative = false,
  className,
}: PublicPortraitAvatarProps) {
  const [imgFailed, setImgFailed] = useState(false);
  const trimmedUrl = avatarUrl?.trim();
  const showImage = Boolean(trimmedUrl && !imgFailed);
  const initials = extractInitials(name);
  const radiusClass =
    shape === "circle" ? "rounded-full" : "rounded-[var(--ph-radius-lg)]";

  if (showImage && trimmedUrl) {
    return (
      <div
        className={cn(
          "relative shrink-0 overflow-hidden border border-[var(--ph-color-border)] bg-[var(--ph-ui-tint-slate-bg)]",
          SIZE_CLASSES[size],
          radiusClass,
          className,
        )}
      >
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img
          src={trimmedUrl}
          alt={decorative ? "" : name}
          aria-hidden={decorative || undefined}
          onError={() => setImgFailed(true)}
          className="h-full w-full object-cover"
        />
      </div>
    );
  }

  return (
    <div
      role={decorative ? undefined : "img"}
      aria-label={decorative ? undefined : `${name} initials avatar`}
      aria-hidden={decorative || undefined}
      className={cn(
        "relative flex shrink-0 items-center justify-center overflow-hidden border border-[var(--ph-ui-tint-slate-border)] bg-[var(--ph-ui-tint-slate-bg)] font-[family-name:var(--ph-font-display)] font-bold tracking-tight text-[var(--ph-color-midnight-navy)] select-none",
        SIZE_CLASSES[size],
        radiusClass,
        className,
      )}
    >
      <span
        aria-hidden="true"
        className="pointer-events-none absolute -right-3 -bottom-3 h-10 w-10 rounded-full bg-[var(--ph-color-soft-gold)] opacity-25"
      />
      <span className="relative z-10">{initials}</span>
    </div>
  );
}
