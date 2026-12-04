"use client";

import React, { useState } from "react";
import Link from "next/link";
import {
  ArrowLeftRight,
  ArrowRight,
  BookOpen,
  CalendarClock,
  CheckCircle2,
  FileText,
  Layers,
  Search,
  Sparkles,
  UserCheck,
  Users,
  Video,
} from "lucide-react";
import { PublicArtwork } from "@/components/public/PublicArtwork";
import { PublicCtaBanner, PublicPillLink } from "@/components/public/PublicCtaBanner";
import { PublicAccentPhrase, PublicEyebrow, PublicHero } from "@/components/public/PublicHero";
import { PublicPageShell } from "@/components/public/PublicPageShell";
import { PublicSection } from "@/components/public/PublicSection";
import { Heading, Text } from "@/components/ui/Typography";

const PROFESSIONAL_SUBCARDS = [
  {
    icon: Search,
    title: "Discover Professionals",
    description:
      "Search and browse qualified practitioners by focus area, consultation type, and profile overview.",
  },
  {
    icon: FileText,
    title: "Explore Services",
    description:
      "Review the specific consultation services and session formats each practitioner chooses to offer.",
  },
  {
    icon: CalendarClock,
    title: "Request Appointments",
    description:
      "View available booking options when offered by the practitioner, with no obligation while browsing.",
  },
  {
    icon: Video,
    title: "Online Consultations",
    description:
      "Connect through private scheduled sessions hosted within PsychHub without session recordings.",
  },
] as const;

const LEARNING_SUBCARDS = [
  {
    icon: Sparkles,
    title: "Programme Discovery",
    description:
      "Explore structured programmes covering practical mental wellness, focus, stress, and life themes.",
  },
  {
    icon: Layers,
    title: "Structured Content",
    description:
      "Progress logically module by module with clear titles, outlines, and transparent difficulty levels.",
  },
  {
    icon: BookOpen,
    title: "Learning Resources",
    description:
      "Access curated educational lessons and guided reflections prepared by mental wellness practitioners.",
  },
  {
    icon: CheckCircle2,
    title: "Learner Access",
    description:
      "Revisit enrolled programmes at your own pace in My Learning whenever your schedule allows.",
  },
] as const;

const PROFESSIONAL_ACCESS_STEPS = [
  {
    number: "01",
    title: "Browse the directory",
    description:
      "Use the Professional Directory to read practitioner profiles, qualifications where published, and listed services.",
  },
  {
    number: "02",
    title: "Select an available service",
    description:
      "Choose a practitioner and review their listed consultation options and any fee or availability guidance.",
  },
  {
    number: "03",
    title: "Sign in to request or book",
    description:
      "Create or sign in to a PsychHub account when you are ready to request a session time.",
  },
] as const;

const PROGRAMME_ACCESS_STEPS = [
  {
    number: "01",
    title: "Explore the catalogue",
    description:
      "Browse self-paced programmes, inspect curriculum outlines, and check any free lesson previews.",
  },
  {
    number: "02",
    title: "Enrol when ready",
    description:
      "Sign in to enrol in a free programme or complete verified checkout where a programme carries a fee.",
  },
  {
    number: "03",
    title: "Learn at your own pace",
    description:
      "Once enrolment is confirmed, return to your programme modules inside My Learning anytime.",
  },
] as const;

/**
 * PUB-03 Services View (`/services`).
 * Reproduces `PUB-03_services.png` (`#professional-support`, `#learning-growth` anchors
 * matching the `Services v` header dropdown) while maintaining strict two-pillar scope
 * (`CONFLICT-08`, `CONFLICT-13`).
 */
export function ServicesPageView() {
  const [activePathway, setActivePathway] = useState<
    "all" | "professionals" | "programmes"
  >("all");

  return (
    <PublicPageShell surface="pearl">
      {/* 1. Split Hero */}
      <PublicHero
        eyebrow="OUR SERVICES"
        titleLevel="h1"
        title={
          <>
            Support and learning,{" "}
            <PublicAccentPhrase>in one place.</PublicAccentPhrase>
          </>
        }
        description="Explore two complementary pathways — connecting with verified mental wellness professionals and learning through structured self-paced programmes."
        actions={
          <div className="flex w-full flex-col gap-3 sm:w-auto sm:flex-row sm:flex-wrap sm:items-center">
            <PublicPillLink
              href="/professionals"
              variant="navy"
              rightIcon={<ArrowRight className="h-4 w-4" aria-hidden="true" />}
            >
              Find a Professional
            </PublicPillLink>
            <PublicPillLink
              href="/programmes"
              variant="outline-navy"
              rightIcon={<ArrowRight className="h-4 w-4" aria-hidden="true" />}
            >
              Explore Programmes
            </PublicPillLink>
          </div>
        }
        artwork={
          <PublicArtwork
            variant="hero-profile"
            alt="PsychHub services pathway illustration"
          />
        }
      />

      {/* 2. Pillar 1 Panel: Professional Support */}
      <PublicSection surface="pearl" spacing="sm">
        <section
          id="professional-support"
          aria-labelledby="pillar-professional-heading"
          className="ph-glass-slate scroll-mt-24 rounded-[24px] p-6 sm:p-8 lg:p-10"
        >
          <div className="grid items-start gap-7 lg:grid-cols-[0.95fr_1.15fr] lg:gap-10">
            <div className="space-y-3.5">
              <div className="ph-glass-pill inline-flex h-12 w-12 items-center justify-center rounded-2xl text-[var(--ph-color-slate-blue)]">
                <Users className="h-6 w-6" aria-hidden="true" />
              </div>
              <div>
                <PublicEyebrow>PROFESSIONAL SUPPORT</PublicEyebrow>
              </div>
              <Heading id="pillar-professional-heading" level="h2" tone="navy">
                Connect with a mental wellness professional.
              </Heading>
              <Text tone="secondary">
                Browse profiles of verified practitioners, review the individual services they
                offer, and request an online session when a consultation service suits your needs.
              </Text>
              <Text variant="supporting" tone="secondary">
                Availability varies by practitioner. Browsing the directory does not create a
                clinical relationship.
              </Text>
              <div className="pt-1.5">
                <PublicPillLink
                  href="/professionals"
                  variant="navy"
                  rightIcon={<ArrowRight className="h-4 w-4" aria-hidden="true" />}
                >
                  Explore Professionals
                </PublicPillLink>
              </div>
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              {PROFESSIONAL_SUBCARDS.map((card) => {
                const Icon = card.icon;
                return (
                  <div
                    key={card.title}
                    className="ph-glass-card ph-interactive-card rounded-[18px] p-5"
                  >
                    <div className="ph-glass-slate inline-flex h-10 w-10 items-center justify-center rounded-xl text-[var(--ph-color-slate-blue)]">
                      <Icon className="h-5 w-5" aria-hidden="true" />
                    </div>
                    <Heading level="h4" tone="navy" className="mt-3.5">
                      {card.title}
                    </Heading>
                    <Text variant="supporting" tone="secondary" className="mt-1">
                      {card.description}
                    </Text>
                  </div>
                );
              })}
            </div>
          </div>
        </section>
      </PublicSection>

      {/* 3. Pillar 2 Panel: Learning & Growth */}
      <PublicSection surface="pearl" spacing="sm">
        <section
          id="learning-growth"
          aria-labelledby="pillar-learning-heading"
          className="ph-glass-gold scroll-mt-24 rounded-[24px] p-6 sm:p-8 lg:p-10"
        >
          <div className="grid items-start gap-7 lg:grid-cols-[0.95fr_1.15fr] lg:gap-10">
            <div className="space-y-4">
              <div className="inline-flex h-12 w-12 items-center justify-center rounded-2xl bg-[var(--ph-color-surface-white)] text-[var(--ph-color-midnight-navy)] shadow-xs">
                <BookOpen className="h-6 w-6" aria-hidden="true" />
              </div>
              <div>
                <PublicEyebrow>LEARNING &amp; GROWTH</PublicEyebrow>
              </div>
              <Heading id="pillar-learning-heading" level="h2" tone="navy">
                Explore learning at your own pace.
              </Heading>
              <Text tone="secondary">
                Self-guided programmes offer structured educational modules created by mental
                wellness professionals so you can learn practical concepts in your own time.
              </Text>
              <Text variant="supporting" tone="secondary">
                Programmes are educational and self-paced; enrolment provides personal learning
                access rather than one-to-one clinical care.
              </Text>
              <div className="pt-2">
                <PublicPillLink
                  href="/programmes"
                  variant="navy"
                  rightIcon={<ArrowRight className="h-4 w-4" aria-hidden="true" />}
                >
                  Explore Programmes
                </PublicPillLink>
              </div>
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              {LEARNING_SUBCARDS.map((card) => {
                const Icon = card.icon;
                return (
                  <div
                    key={card.title}
                    className="ph-glass-card ph-interactive-card rounded-[18px] p-5"
                  >
                    <div className="ph-glass-gold inline-flex h-10 w-10 items-center justify-center rounded-xl text-[var(--ph-color-midnight-navy)]">
                      <Icon className="h-5 w-5" aria-hidden="true" />
                    </div>
                    <Heading level="h4" tone="navy" className="mt-3.5">
                      {card.title}
                    </Heading>
                    <Text variant="supporting" tone="secondary" className="mt-1">
                      {card.description}
                    </Text>
                  </div>
                );
              })}
            </div>
          </div>
        </section>
      </PublicSection>

      {/* 4. One Place to Discover */}
      <PublicSection surface="white" spacing="md">
        <div className="relative mx-auto max-w-3xl text-center">
          <div className="pointer-events-none absolute top-1/2 -left-16 hidden h-28 w-28 -translate-y-1/2 opacity-50 md:block">
            <PublicArtwork variant="leaf-cluster" tone="slate" />
          </div>
          <div className="pointer-events-none absolute top-1/2 -right-16 hidden h-28 w-28 -translate-y-1/2 opacity-50 md:block">
            <PublicArtwork variant="leaf-cluster" tone="gold" />
          </div>

          <PublicEyebrow>ONE PLACE TO DISCOVER</PublicEyebrow>
          <Heading level="h2" tone="navy" className="mt-3">
            Find what you&apos;re looking for. Explore what&apos;s available.
          </Heading>
          <Text tone="secondary" className="mx-auto mt-3 max-w-xl">
            Move seamlessly between individual professional support and self-paced educational
            programmes depending on your needs.
          </Text>

          <div className="mt-7 inline-flex flex-wrap items-center justify-center gap-3">
            <Link
              href="/professionals"
              className="inline-flex items-center gap-2 rounded-full border border-[var(--ph-color-border)] bg-[var(--ph-ui-tint-slate-subtle)] px-5 py-2.5 text-[14px] font-semibold text-[var(--ph-color-midnight-navy)] transition-colors hover:border-[var(--ph-color-slate-blue)]"
            >
              <UserCheck className="h-4 w-4 text-[var(--ph-color-slate-blue)]" aria-hidden="true" />
              <span>Professionals</span>
            </Link>
            <span
              aria-hidden="true"
              className="inline-flex h-8 w-8 items-center justify-center rounded-full bg-[var(--ph-color-pearl)] text-[var(--ph-color-slate-blue)]"
            >
              <ArrowLeftRight className="h-4 w-4" />
            </span>
            <Link
              href="/programmes"
              className="inline-flex items-center gap-2 rounded-full border border-[var(--ph-color-border)] bg-[var(--ph-ui-tint-gold-subtle)] px-5 py-2.5 text-[14px] font-semibold text-[var(--ph-color-midnight-navy)] transition-colors hover:border-[var(--ph-color-soft-gold)]"
            >
              <BookOpen className="h-4 w-4 text-[var(--ph-color-midnight-navy)]" aria-hidden="true" />
              <span>Programmes</span>
            </Link>
          </div>
        </div>
      </PublicSection>

      {/* 5. How You Access Each Pathway (with interactive pathway focus toggle) */}
      <PublicSection surface="pearl" spacing="sm">
        <div className="mx-auto max-w-2xl text-center">
          <Heading level="h2" tone="navy">
            How you access each pathway
          </Heading>
          <Text tone="secondary" className="mt-2">
            Clear steps whether you are choosing direct practitioner support or enrolling in a
            programme.
          </Text>

          <div
            role="tablist"
            aria-label="Filter pathway steps"
            className="ph-glass-pill mt-4 inline-flex flex-wrap items-center justify-center gap-1.5 rounded-full p-1.5"
          >
            {[
              { id: "all", label: "Both Pathways" },
              { id: "professionals", label: "Professional Services" },
              { id: "programmes", label: "Learning Programmes" },
            ].map((tab) => {
              const selected = activePathway === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  role="tab"
                  aria-selected={selected}
                  onClick={() =>
                    setActivePathway(tab.id as "all" | "professionals" | "programmes")
                  }
                  className={
                    selected
                      ? "rounded-full bg-[var(--ph-color-midnight-navy)] px-4 py-1.5 text-[13px] font-semibold text-white transition-colors cursor-pointer"
                      : "rounded-full px-4 py-1.5 text-[13px] font-medium text-[var(--ph-color-text-secondary)] hover:text-[var(--ph-color-midnight-navy)] transition-colors cursor-pointer"
                  }
                >
                  {tab.label}
                </button>
              );
            })}
          </div>
        </div>

        <div
          className={
            activePathway === "all"
              ? "mt-6 grid gap-5 lg:grid-cols-2"
              : "mx-auto mt-6 grid max-w-2xl gap-5 grid-cols-1"
          }
        >
          {(activePathway === "all" || activePathway === "professionals") && (
            <div className="ph-glass-card ph-interactive-card rounded-[20px] p-6 sm:p-7">
              <div className="flex items-center justify-between border-b border-[var(--ph-color-border)] pb-3.5">
                <Heading level="h3" tone="navy">
                  Professional Services
                </Heading>
                <span className="ph-glass-slate rounded-full px-3 py-1 text-[12px] font-semibold text-[var(--ph-color-slate-blue)]">
                  1-to-1 Support
                </span>
              </div>
              <ol className="mt-5 space-y-4">
                {PROFESSIONAL_ACCESS_STEPS.map((step) => (
                  <li key={step.number} className="flex items-start gap-4">
                    <span className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[var(--ph-color-slate-blue)] text-[12px] font-bold text-white">
                      {step.number}
                    </span>
                    <div>
                      <p className="font-[family-name:var(--ph-font-display)] text-[16px] font-bold text-[var(--ph-color-midnight-navy)]">
                        {step.title}
                      </p>
                      <Text variant="supporting" tone="secondary" className="mt-0.5">
                        {step.description}
                      </Text>
                    </div>
                  </li>
                ))}
              </ol>
            </div>
          )}

          {(activePathway === "all" || activePathway === "programmes") && (
            <div className="ph-glass-card ph-interactive-card rounded-[20px] p-6 sm:p-7">
              <div className="flex items-center justify-between border-b border-[var(--ph-color-border)] pb-3.5">
                <Heading level="h3" tone="navy">
                  Learning Programmes
                </Heading>
                <span className="ph-glass-gold rounded-full px-3 py-1 text-[12px] font-semibold text-[var(--ph-color-midnight-navy)]">
                  Self-Paced
                </span>
              </div>
              <ol className="mt-5 space-y-4">
                {PROGRAMME_ACCESS_STEPS.map((step) => (
                  <li key={step.number} className="flex items-start gap-4">
                    <span className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[var(--ph-color-soft-gold)] text-[12px] font-bold text-[var(--ph-color-midnight-navy)]">
                      {step.number}
                    </span>
                    <div>
                      <p className="font-[family-name:var(--ph-font-display)] text-[16px] font-bold text-[var(--ph-color-midnight-navy)]">
                        {step.title}
                      </p>
                      <Text variant="supporting" tone="secondary" className="mt-0.5">
                        {step.description}
                      </Text>
                    </div>
                  </li>
                ))}
              </ol>
            </div>
          )}
        </div>
      </PublicSection>

      {/* 6. Bottom Dark CTA Banner */}
      <PublicSection surface="pearl" spacing="sm">
        <PublicCtaBanner
          variant="navy"
          contained={false}
          eyebrow="GET STARTED"
          title="Where would you like to begin?"
          description="Explore verified professionals or browse structured programmes to find the right starting point."
          artwork={<PublicArtwork variant="leaf-cluster" tone="mixed" />}
          actions={
            <>
              <PublicPillLink
                href="/professionals"
                variant="gold-on-navy"
                rightIcon={<ArrowRight className="h-4 w-4" aria-hidden="true" />}
              >
                Find a Professional
              </PublicPillLink>
              <PublicPillLink
                href="/programmes"
                variant="outline-white"
                rightIcon={<ArrowRight className="h-4 w-4" aria-hidden="true" />}
              >
                Browse Programmes
              </PublicPillLink>
            </>
          }
        />
      </PublicSection>
    </PublicPageShell>
  );
}
