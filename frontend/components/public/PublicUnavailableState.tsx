import React from "react";
import { Home, Mail, RefreshCw } from "lucide-react";
import { Container } from "@/components/layout/Container";
import { Button } from "@/components/ui/Button";
import { Heading, Text } from "@/components/ui/Typography";
import { cn } from "@/lib/utils/cn";
import { PublicArtwork } from "./PublicArtwork";
import { PublicPillLink } from "./PublicCtaBanner";
import { PublicAccentPhrase } from "./PublicHero";

export type PublicUnavailableScenario =
  | "not-found"
  | "professional-unavailable"
  | "programme-unavailable"
  | "expired-link"
  | "service-unavailable";

export interface PublicUnavailableStateProps {
  scenario?: PublicUnavailableScenario;
  titlePrefix?: string;
  titleAccent?: string;
  description?: string;
  primaryHref?: string;
  primaryLabel?: string;
  secondaryHref?: string;
  secondaryLabel?: string;
  onRetry?: () => void;
  retryLabel?: string;
  className?: string;
}

const SCENARIO_DEFAULTS: Record<
  PublicUnavailableScenario,
  {
    titlePrefix: string;
    titleAccent: string;
    description: string;
    primaryHref: string;
    primaryLabel: string;
  }
> = {
  "not-found": {
    titlePrefix: "We couldn’t find ",
    titleAccent: "that page.",
    description:
      "The page may have moved, or it may no longer be available. Let’s help you find your way.",
    primaryHref: "/",
    primaryLabel: "Return Home",
  },
  "professional-unavailable": {
    titlePrefix: "This profile is ",
    titleAccent: "unavailable.",
    description:
      "This professional profile is currently unavailable or no longer listed on PsychHub.",
    primaryHref: "/professionals",
    primaryLabel: "Browse Professionals",
  },
  "programme-unavailable": {
    titlePrefix: "This programme is ",
    titleAccent: "unavailable.",
    description:
      "This learning programme is currently unavailable or no longer published.",
    primaryHref: "/programmes",
    primaryLabel: "Browse Programmes",
  },
  "expired-link": {
    titlePrefix: "This link has ",
    titleAccent: "expired.",
    description:
      "The link you followed is no longer active. Return home or contact PsychHub if you need assistance.",
    primaryHref: "/",
    primaryLabel: "Return Home",
  },
  "service-unavailable": {
    titlePrefix: "This page is ",
    titleAccent: "temporarily unavailable.",
    description:
      "We are having trouble loading this information right now. Please try again shortly or contact our team.",
    primaryHref: "/",
    primaryLabel: "Return Home",
  },
};

/**
 * Reusable `PUB-13` Not Found & Unavailable Resource recovery block.
 * Never exposes stack traces, server paths, raw SQL errors, or internal UUIDs.
 */
export function PublicUnavailableState({
  scenario = "not-found",
  titlePrefix,
  titleAccent,
  description,
  primaryHref,
  primaryLabel,
  secondaryHref = "/contact",
  secondaryLabel = "Contact PsychHub",
  onRetry,
  retryLabel = "Try Again",
  className,
}: PublicUnavailableStateProps) {
  const preset = SCENARIO_DEFAULTS[scenario];
  const resolvedPrefix = titlePrefix ?? preset.titlePrefix;
  const resolvedAccent = titleAccent ?? preset.titleAccent;
  const resolvedDescription = description ?? preset.description;
  const resolvedPrimaryHref = primaryHref ?? preset.primaryHref;
  const resolvedPrimaryLabel = primaryLabel ?? preset.primaryLabel;

  return (
    <section
      className={cn(
        "relative flex min-h-[60vh] w-full items-center justify-center overflow-hidden bg-[var(--ph-color-pearl)] py-14 sm:py-20",
        className,
      )}
    >
      {/* Subtle corner decorative washes matching PUB-13 mockup */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -top-12 -right-12 h-56 w-56 rounded-full bg-[var(--ph-color-cool-grey)] opacity-20"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -bottom-16 -left-16 h-64 w-64 rounded-full bg-[var(--ph-color-soft-gold)] opacity-15"
      />

      <Container size="md" className="relative z-10">
        <div className="mx-auto flex max-w-xl flex-col items-center text-center">
          <div className="mb-6 w-full max-w-[260px] sm:max-w-[300px]">
            <PublicArtwork variant="signpost-404" />
          </div>

          <Heading level="display" tone="navy" className="text-balance">
            {resolvedPrefix}
            {resolvedAccent && (
              <PublicAccentPhrase>{resolvedAccent}</PublicAccentPhrase>
            )}
          </Heading>

          <Text
            variant="body"
            tone="secondary"
            className="mt-4 max-w-md text-[16px] leading-relaxed"
          >
            {resolvedDescription}
          </Text>

          <div className="mt-8 flex w-full flex-col items-stretch justify-center gap-3 sm:w-auto sm:flex-row sm:flex-wrap sm:items-center">
            {onRetry && (
              <Button
                type="button"
                variant="primary"
                size="lg"
                onClick={onRetry}
                leftIcon={<RefreshCw className="h-4 w-4" aria-hidden="true" />}
                className="min-h-[44px] rounded-full px-6"
              >
                {retryLabel}
              </Button>
            )}

            <PublicPillLink
              href={resolvedPrimaryHref}
              variant={onRetry ? "outline-navy" : "navy"}
              leftIcon={<Home className="h-4 w-4" aria-hidden="true" />}
            >
              {resolvedPrimaryLabel}
            </PublicPillLink>

            <PublicPillLink
              href={secondaryHref}
              variant="outline-navy"
              leftIcon={<Mail className="h-4 w-4" aria-hidden="true" />}
            >
              {secondaryLabel}
            </PublicPillLink>
          </div>
        </div>
      </Container>
    </section>
  );
}
