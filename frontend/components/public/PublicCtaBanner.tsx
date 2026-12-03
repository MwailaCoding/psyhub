import React from "react";
import Link from "next/link";
import { Container } from "@/components/layout/Container";
import { Heading, Text } from "@/components/ui/Typography";
import { cn } from "@/lib/utils/cn";
import { PublicEyebrow } from "./PublicHero";

export type PublicCtaBannerVariant = "navy" | "gold-tint" | "slate-tint";

export interface PublicPillLinkProps {
  href: string;
  children: React.ReactNode;
  variant?:
    | "navy"
    | "outline-navy"
    | "gold-on-navy"
    | "outline-white";
  size?: "md" | "lg";
  leftIcon?: React.ReactNode;
  rightIcon?: React.ReactNode;
  className?: string;
}

const PILL_VARIANTS: Record<
  NonNullable<PublicPillLinkProps["variant"]>,
  string
> = {
  navy: "bg-[var(--ph-color-midnight-navy)] text-[var(--ph-color-surface-white)] border border-transparent hover:bg-[var(--ph-ui-navy-hover)]",
  "outline-navy":
    "bg-[var(--ph-color-surface-white)] text-[var(--ph-color-midnight-navy)] border border-[var(--ph-ui-input-border)] hover:bg-[var(--ph-color-pearl)] hover:border-[var(--ph-color-midnight-navy)]",
  "gold-on-navy":
    "bg-[var(--ph-ui-gold-pill-bg)] text-[var(--ph-color-midnight-navy)] border border-transparent hover:bg-[var(--ph-ui-gold-pill-hover)]",
  "outline-white":
    "bg-transparent text-[var(--ph-color-surface-white)] border border-[var(--ph-color-cool-grey)] hover:bg-[var(--ph-ui-navy-surface-subtle)]",
};

/**
 * Pill-shaped CTA link matching PsychHub public website mockups with WCAG 2.2 AA contrast.
 */
export function PublicPillLink({
  href,
  children,
  variant = "navy",
  size = "lg",
  leftIcon,
  rightIcon,
  className,
}: PublicPillLinkProps) {
  return (
    <Link
      href={href}
      className={cn(
        "inline-flex items-center justify-center gap-2 rounded-full font-[family-name:var(--ph-font-body)] font-semibold transition-colors duration-150",
        "focus-visible:outline-2 focus-visible:outline-offset-2",
        variant === "gold-on-navy" || variant === "outline-white"
          ? "focus-visible:outline-[var(--ph-color-soft-gold)]"
          : "focus-visible:outline-[var(--ph-ui-focus-ring)]",
        size === "lg" ? "min-h-[44px] px-6 py-2.5 text-[15px]" : "min-h-[40px] px-5 py-2 text-[14px]",
        PILL_VARIANTS[variant],
        className,
      )}
    >
      {leftIcon && <span className="inline-flex shrink-0">{leftIcon}</span>}
      <span>{children}</span>
      {rightIcon && <span className="inline-flex shrink-0">{rightIcon}</span>}
    </Link>
  );
}

export interface PublicCtaBannerProps {
  variant?: PublicCtaBannerVariant;
  eyebrow?: string;
  title: React.ReactNode;
  description?: React.ReactNode;
  icon?: React.ReactNode;
  artwork?: React.ReactNode;
  actions: React.ReactNode;
  showDividerRule?: boolean;
  contained?: boolean;
  className?: string;
}

const BANNER_SURFACE_CLASSES: Record<PublicCtaBannerVariant, string> = {
  navy: "bg-[var(--ph-color-midnight-navy)] text-[var(--ph-color-surface-white)] border border-transparent",
  "gold-tint":
    "bg-[var(--ph-ui-tint-gold-bg)] text-[var(--ph-color-text-primary)] border border-[var(--ph-ui-tint-gold-border)]",
  "slate-tint":
    "bg-[var(--ph-ui-tint-slate-bg)] text-[var(--ph-color-text-primary)] border border-[var(--ph-ui-tint-slate-border)]",
};

/**
 * Shared Public CTA Banner (`PUB-01` Pro invite, `PUB-02`/`PUB-03` bottom dark CTA,
 * `PUB-06` publish banner, `PUB-07` access banner, `PUB-09` help banner).
 */
export function PublicCtaBanner({
  variant = "navy",
  eyebrow,
  title,
  description,
  icon,
  artwork,
  actions,
  showDividerRule = false,
  contained = true,
  className,
}: PublicCtaBannerProps) {
  const isDark = variant === "navy";

  const bannerContent = (
    <div
      data-banner-variant={variant}
      className={cn(
        "relative overflow-hidden rounded-[var(--ph-radius-xl)] px-6 py-7 sm:px-9 sm:py-9 shadow-[var(--ph-ui-shadow-md)]",
        BANNER_SURFACE_CLASSES[variant],
        className,
      )}
    >
      {artwork && (
        <div
          aria-hidden="true"
          className="pointer-events-none absolute right-6 bottom-0 hidden w-40 opacity-25 md:block"
        >
          {artwork}
        </div>
      )}

      <div className="relative z-10 flex flex-col gap-6 lg:flex-row lg:items-center lg:justify-between">
        <div className="flex items-start gap-4 sm:gap-5">
          {icon && (
            <div
              className={cn(
                "flex h-12 w-12 shrink-0 items-center justify-center rounded-full",
                isDark
                  ? "bg-[var(--ph-ui-navy-surface-subtle)] text-[var(--ph-color-soft-gold)]"
                  : "bg-[var(--ph-color-surface-white)] text-[var(--ph-color-midnight-navy)] border border-[var(--ph-color-border)]",
              )}
            >
              {icon}
            </div>
          )}

          {showDividerRule && (
            <div
              aria-hidden="true"
              className="hidden sm:block w-[2px] self-stretch rounded-full bg-[var(--ph-color-soft-gold)] opacity-80"
            />
          )}

          <div className="flex flex-col gap-2">
            {eyebrow && (
              <PublicEyebrow tone={isDark ? "dark" : "light"}>
                {eyebrow}
              </PublicEyebrow>
            )}
            <Heading level="h2" tone={isDark ? "inverse" : "navy"}>
              {title}
            </Heading>
            {description && (
              <div className="max-w-2xl">
                {typeof description === "string" ? (
                  <Text
                    variant="body"
                    tone={isDark ? "cool-grey" : "secondary"}
                    className="leading-relaxed"
                  >
                    {description}
                  </Text>
                ) : (
                  description
                )}
              </div>
            )}
          </div>
        </div>

        <div className="flex shrink-0 flex-col gap-3 sm:flex-row sm:flex-wrap lg:flex-col xl:flex-row lg:items-end xl:items-center">
          {actions}
        </div>
      </div>
    </div>
  );

  if (!contained) {
    return bannerContent;
  }

  return <Container>{bannerContent}</Container>;
}
