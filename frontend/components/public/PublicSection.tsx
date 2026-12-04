import React from "react";
import { Container, type ContainerProps } from "@/components/layout/Container";
import { cn } from "@/lib/utils/cn";

export type PublicSectionSurface =
  | "pearl"
  | "white"
  | "navy"
  | "gold-tint"
  | "slate-tint";

export type PublicSectionSpacing = "none" | "sm" | "md" | "lg";

export interface PublicSectionProps extends React.HTMLAttributes<HTMLElement> {
  surface?: PublicSectionSurface;
  spacing?: PublicSectionSpacing;
  contained?: boolean;
  containerSize?: ContainerProps["size"];
}

const SURFACE_CLASSES: Record<PublicSectionSurface, string> = {
  pearl: "bg-[var(--ph-color-pearl)] text-[var(--ph-color-text-primary)] ph-page-aura",
  white:
    "bg-[var(--ph-color-surface-white)] text-[var(--ph-color-text-primary)]",
  navy: "bg-[var(--ph-color-midnight-navy)] text-[var(--ph-color-surface-white)]",
  "gold-tint":
    "ph-glass-gold text-[var(--ph-color-text-primary)]",
  "slate-tint":
    "ph-glass-slate text-[var(--ph-color-text-primary)]",
};

const SPACING_CLASSES: Record<PublicSectionSpacing, string> = {
  none: "py-0",
  sm: "py-4 sm:py-5",
  md: "py-5 sm:py-7",
  lg: "py-7 sm:py-10",
};

/**
 * Reusable Public Website Section band supporting official brand surfaces
 * (`pearl`, `white`, `navy`, `gold-tint`, `slate-tint`) and 8-point rhythm.
 */
export function PublicSection({
  surface = "pearl",
  spacing = "md",
  contained = true,
  containerSize = "xl",
  className,
  children,
  ...props
}: PublicSectionProps) {
  return (
    <section
      data-surface={surface}
      className={cn(
        "relative w-full",
        SURFACE_CLASSES[surface],
        SPACING_CLASSES[spacing],
        className,
      )}
      {...props}
    >
      {contained ? (
        <Container size={containerSize}>{children}</Container>
      ) : (
        children
      )}
    </section>
  );
}
