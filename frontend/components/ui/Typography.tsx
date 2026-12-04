import React from "react";
import { cn } from "@/lib/utils/cn";

export type HeadingLevel = "display" | "h1" | "h2" | "h3" | "h4";

export interface HeadingProps extends React.HTMLAttributes<HTMLHeadingElement> {
  level?: HeadingLevel;
  as?: "h1" | "h2" | "h3" | "h4" | "p" | "span";
  tone?: "navy" | "slate" | "inverse";
}

const LEVEL_CLASSES: Record<HeadingLevel, string> = {
  display:
    "font-[family-name:var(--ph-font-display)] text-[length:var(--ph-type-display)] font-semibold leading-[1.14] tracking-[-0.015em]",
  h1: "font-[family-name:var(--ph-font-display)] text-[length:var(--ph-type-h1)] font-semibold leading-[1.18] tracking-[-0.012em]",
  h2: "font-[family-name:var(--ph-font-display)] text-[length:var(--ph-type-h2)] font-semibold leading-[1.24] tracking-[-0.008em]",
  h3: "font-[family-name:var(--ph-font-display)] text-[length:var(--ph-type-h3)] font-semibold leading-[1.3]",
  h4: "font-[family-name:var(--ph-font-display)] text-[length:var(--ph-type-h4)] font-semibold leading-[1.35]",
};

const HEADING_TONE_CLASSES: Record<NonNullable<HeadingProps["tone"]>, string> = {
  navy: "text-[var(--ph-color-midnight-navy)]",
  slate: "text-[var(--ph-color-slate-blue)]",
  inverse: "text-[var(--ph-color-surface-white)]",
};

export function Heading({
  level = "h2",
  as,
  tone = "navy",
  className,
  children,
  ...props
}: HeadingProps) {
  const Tag = as ?? (level === "display" ? "h1" : level);
  return (
    <Tag
      className={cn(LEVEL_CLASSES[level], HEADING_TONE_CLASSES[tone], className)}
      {...props}
    >
      {children}
    </Tag>
  );
}

export interface TextProps extends React.HTMLAttributes<HTMLParagraphElement> {
  variant?: "body" | "supporting" | "caption";
  tone?: "primary" | "secondary" | "navy" | "slate" | "inverse" | "cool-grey";
  as?: "p" | "span" | "div";
}

const TEXT_VARIANT_CLASSES: Record<NonNullable<TextProps["variant"]>, string> = {
  body: "font-[family-name:var(--ph-font-body)] text-[length:var(--ph-type-body)] leading-[1.6]",
  supporting:
    "font-[family-name:var(--ph-font-body)] text-[length:var(--ph-type-supporting)] leading-[1.5]",
  caption:
    "font-[family-name:var(--ph-font-body)] text-xs leading-[1.45]",
};

const TEXT_TONE_CLASSES: Record<NonNullable<TextProps["tone"]>, string> = {
  primary: "text-[var(--ph-color-text-primary)]",
  secondary: "text-[var(--ph-color-text-secondary)]",
  navy: "text-[var(--ph-color-midnight-navy)]",
  slate: "text-[var(--ph-color-slate-blue)]",
  inverse: "text-[var(--ph-color-surface-white)]",
  // Cool Grey is strictly for dark Midnight Navy surfaces (WCAG 8.04:1), never Pearl/White
  "cool-grey": "text-[var(--ph-color-cool-grey)]",
};

export function Text({
  variant = "body",
  tone = "primary",
  as = "p",
  className,
  children,
  ...props
}: TextProps) {
  const Tag = as;
  return (
    <Tag
      className={cn(
        TEXT_VARIANT_CLASSES[variant],
        TEXT_TONE_CLASSES[tone],
        className,
      )}
      {...props}
    >
      {children}
    </Tag>
  );
}
