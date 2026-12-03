import React from "react";
import {
  type ApprovedLogoVariant,
  LOGO_HORIZONTAL_MIN_WIDTH_PX,
  resolveLogoForSurface,
} from "@/lib/brand/assets";
import { cn } from "@/lib/utils/cn";

export type BrandLogoSurface = "pearl" | "white" | "muted" | "navy" | "slate";

export interface BrandLogoProps {
  /** Surface behind the logo; enforces light/dark polarity rules from LOGO_USAGE_GUIDE.md. */
  surface?: BrandLogoSurface;
  /** Optional explicit approved variant (automatically coerced on dark surfaces). */
  variant?: ApprovedLogoVariant;
  /** Rendered width in px; clamped to >= 240px per Brand Guidelines §02. */
  width?: number;
  /** Apply recommended clear-space buffer around the logo container. */
  withClearSpace?: boolean;
  alt?: string;
  className?: string;
}

/**
 * Approved Staging Horizontal Brand Logo Component.
 *
 * Enforces PH-IMPL-001 governance rules:
 * - Uses ONLY the 6 verified horizontal PNG files in /brand/logos/.
 * - Enforces light/dark surface pairing (never places full-colour logo on dark navy).
 * - Locks native 1344:443 (3.034:1) aspect ratio (`height: auto`, `object-contain`).
 * - Enforces >= 240px minimum width for full horizontal lockup with tagline.
 */
export function BrandLogo({
  surface = "pearl",
  variant,
  width = 260,
  withClearSpace = false,
  alt = "PsychHub — Learn • Connect • Thrive",
  className,
}: BrandLogoProps) {
  const asset = resolveLogoForSurface(surface, variant);
  const clampedWidth = Math.max(width, LOGO_HORIZONTAL_MIN_WIDTH_PX);

  return (
    <span
      className={cn(
        "inline-flex items-center select-none",
        withClearSpace && "p-4 sm:p-5",
        className,
      )}
    >
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img
        src={asset.src}
        alt={alt}
        width={clampedWidth}
        height={Math.round(clampedWidth / asset.aspectRatio)}
        data-brand-variant={asset.variant}
        data-brand-surface={surface}
        style={{
          width: `${clampedWidth}px`,
          minWidth: `${LOGO_HORIZONTAL_MIN_WIDTH_PX}px`,
          height: "auto",
          aspectRatio: `${asset.width} / ${asset.height}`,
        }}
        className="block max-w-full object-contain"
      />
    </span>
  );
}
