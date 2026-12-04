import React from "react";
import { Container } from "@/components/layout/Container";
import { Heading, Text, type HeadingLevel } from "@/components/ui/Typography";
import { cn } from "@/lib/utils/cn";

export interface PublicEyebrowProps {
  children: React.ReactNode;
  tone?: "light" | "dark";
  showRule?: boolean;
  className?: string;
}

/**
 * Section/Hero uppercase eyebrow paired with a decorative Soft Gold rule (`CONFLICT-06`).
 */
export function PublicEyebrow({
  children,
  tone = "light",
  showRule = true,
  className,
}: PublicEyebrowProps) {
  return (
    <div className={cn("inline-flex items-center gap-3", className)}>
      <span
        className={cn(
          "font-[family-name:var(--ph-font-body)] text-[12px] sm:text-[13px] font-bold uppercase tracking-[0.12em]",
          tone === "dark"
            ? "text-[var(--ph-color-soft-gold)]"
            : "text-[var(--ph-color-midnight-navy)]",
        )}
      >
        {children}
      </span>
      {showRule && (
        <span
          aria-hidden="true"
          className="h-[2px] w-9 rounded-full bg-[var(--ph-color-soft-gold)]"
        />
      )}
    </div>
  );
}

export interface PublicAccentPhraseProps {
  children: React.ReactNode;
  underline?: boolean;
  className?: string;
}

/**
 * Calm editorial emphasis phrase using Lora italic in WCAG-safe Slate Blue
 * paired with a hairline Soft Gold underline.
 */
export function PublicAccentPhrase({
  children,
  underline = true,
  className,
}: PublicAccentPhraseProps) {
  return (
    <span
      className={cn(
        "relative inline-block italic font-medium text-[var(--ph-color-slate-blue)]",
        underline && "pb-1",
        className,
      )}
    >
      <span className="relative z-10">{children}</span>
      {underline && (
        <span
          aria-hidden="true"
          className="absolute right-0 bottom-0 left-0 z-0 h-[2.5px] rounded-full bg-[var(--ph-color-soft-gold)] opacity-85"
        />
      )}
    </span>
  );
}

export interface PublicHeroProps {
  eyebrow?: string;
  title: React.ReactNode;
  titleLevel?: Extract<HeadingLevel, "display" | "h1">;
  description?: React.ReactNode;
  tagline?: string;
  meta?: React.ReactNode;
  actions?: React.ReactNode;
  searchBar?: React.ReactNode;
  artwork?: React.ReactNode;
  withWash?: boolean;
  className?: string;
}

/**
 * Reusable Public Website Hero supporting asymmetric split composition
 * (copy left, bespoke botanical SVG right) and optional elevated search bar slot.
 */
export function PublicHero({
  eyebrow,
  title,
  titleLevel = "h1",
  description,
  tagline,
  meta,
  actions,
  searchBar,
  artwork,
  withWash = true,
  className,
}: PublicHeroProps) {
  return (
    <section
      className={cn(
        "relative w-full overflow-hidden bg-[var(--ph-color-pearl)] pt-5 pb-6 sm:pt-7 sm:pb-8",
        withWash && "ph-hero-wash",
        className,
      )}
    >
      {withWash && (
        <>
          <span
            aria-hidden="true"
            className="pointer-events-none absolute -top-20 right-[8%] h-72 w-72 rounded-full bg-[var(--ph-color-slate-blue)]/14 blur-3xl"
          />
          <span
            aria-hidden="true"
            className="pointer-events-none absolute -bottom-24 right-[22%] h-64 w-64 rounded-full bg-[var(--ph-color-soft-gold)]/18 blur-3xl"
          />
        </>
      )}
      <Container className="relative z-10">
        <div
          className={cn(
            "grid items-center gap-6 lg:gap-8",
            artwork ? "lg:grid-cols-12" : "grid-cols-1",
          )}
        >
          <div
            className={cn(
              "flex flex-col items-start gap-3",
              artwork ? "lg:col-span-7" : "max-w-3xl",
            )}
          >
            {eyebrow && <PublicEyebrow>{eyebrow}</PublicEyebrow>}

            <Heading level={titleLevel} tone="navy" className="max-w-2xl">
              {title}
            </Heading>

            {description && (
              <div className="max-w-xl">
                {typeof description === "string" ? (
                  <Text
                    variant="body"
                    tone="secondary"
                    className="text-[15px] sm:text-[16px] leading-relaxed"
                  >
                    {description}
                  </Text>
                ) : (
                  description
                )}
              </div>
            )}

            {tagline && (
              <p className="inline-flex items-center gap-2 border-l-[3px] border-[var(--ph-color-soft-gold)] pl-3 text-[14px] font-semibold tracking-wide text-[var(--ph-color-slate-blue)]">
                {tagline}
              </p>
            )}

            {meta && (
              <div className="flex flex-wrap items-center gap-x-5 gap-y-2 pt-0.5 text-[13px] font-medium text-[var(--ph-color-text-secondary)]">
                {meta}
              </div>
            )}

            {actions && (
              <div className="mt-1 flex w-full flex-col gap-3 sm:w-auto sm:flex-row sm:flex-wrap sm:items-center">
                {actions}
              </div>
            )}
          </div>

          {artwork && (
            <div className="mx-auto w-full max-w-[220px] sm:max-w-[260px] lg:col-span-5 lg:max-w-[330px]">
              {artwork}
            </div>
          )}
        </div>

        {searchBar && <div className="mt-5 sm:mt-6">{searchBar}</div>}
      </Container>
    </section>
  );
}
