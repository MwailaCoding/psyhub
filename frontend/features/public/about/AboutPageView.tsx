import React from "react";
import Link from "next/link";
import {
  ArrowRight,
  BookOpen,
  Compass,
  Eye,
  HeartHandshake,
  Lock,
  ShieldCheck,
  Sparkles,
  TrendingUp,
  UserCheck,
  Users,
} from "lucide-react";
import { PublicArtwork } from "@/components/public/PublicArtwork";
import { PublicCtaBanner, PublicPillLink } from "@/components/public/PublicCtaBanner";
import { PublicAccentPhrase, PublicEyebrow, PublicHero } from "@/components/public/PublicHero";
import { PublicPageShell } from "@/components/public/PublicPageShell";
import { PublicSection } from "@/components/public/PublicSection";
import { Heading, Text } from "@/components/ui/Typography";

const JOURNEY_STEPS = [
  {
    step: "01",
    icon: Compass,
    title: "Discover",
    description:
      "Browse verified mental wellness professionals and structured learning programmes in one organised directory.",
  },
  {
    step: "02",
    icon: UserCheck,
    title: "Choose",
    description:
      "Compare areas of focus, consultation services, and self-paced learning topics to find what suits your needs.",
  },
  {
    step: "03",
    icon: Sparkles,
    title: "Access",
    description:
      "Create your account to request available consultation services or enrol directly in learning programmes.",
  },
  {
    step: "04",
    icon: TrendingUp,
    title: "Grow",
    description:
      "Engage at your own pace with practical structured materials or one-to-one professional sessions.",
  },
] as const;

const APPROACH_PILLARS = [
  {
    icon: ShieldCheck,
    title: "Trust",
    description:
      "Practitioners listed on PsychHub go through platform review so you know who you are connecting with.",
  },
  {
    icon: Lock,
    title: "Privacy",
    description:
      "Your personal details and account activity are handled responsibly with clear data boundaries.",
  },
  {
    icon: Eye,
    title: "Accessibility",
    description:
      "Clear navigation, readable guidance, and transparent pathways help you explore support with confidence.",
  },
  {
    icon: HeartHandshake,
    title: "Respect",
    description:
      "A calm, inclusive environment built to respect individual experiences and personal pace.",
  },
] as const;

/**
 * PUB-02 About PsychHub View (`/about`).
 * Matches `PUB-02_about.png` while upholding safeguarding rules (`CONFLICT-08`):
 * no invented founding dates, team bios, impact metrics, awards, or partnerships.
 */
export function AboutPageView() {
  return (
    <PublicPageShell surface="pearl">
      {/* 1. Split Hero */}
      <PublicHero
        eyebrow="ABOUT PSYCHHUB"
        titleLevel="h1"
        title={
          <>
            A little more{" "}
            <PublicAccentPhrase>about PsychHub.</PublicAccentPhrase>
          </>
        }
        description="PsychHub brings together qualified mental wellness professionals and structured self-guided learning programmes in one calm, welcoming platform."
        tagline="Learn • Connect • Thrive"
        artwork={
          <PublicArtwork
            variant="hero-profile"
            alt="PsychHub botanical profile illustration"
          />
        }
      />

      {/* 2. Our Purpose Dark Banner */}
      <PublicSection surface="pearl" spacing="sm">
        <div className="relative overflow-hidden rounded-[24px] bg-[var(--ph-color-midnight-navy)] px-6 py-10 text-white sm:px-10 sm:py-12 lg:px-14">
          <div className="pointer-events-none absolute -right-10 bottom-0 h-56 w-56 opacity-25 sm:h-72 sm:w-72">
            <PublicArtwork variant="leaf-cluster" tone="mixed" />
          </div>
          <div className="relative z-10 grid items-center gap-8 lg:grid-cols-[1fr_auto]">
            <div className="max-w-2xl space-y-4">
              <PublicEyebrow tone="dark">OUR PURPOSE</PublicEyebrow>
              <Heading level="h2" tone="inverse">
                Mental wellness support and learning, brought together.
              </Heading>
              <Text tone="cool-grey" className="leading-relaxed">
                Finding trustworthy mental wellness information and support can feel fragmented.
                PsychHub was designed to make it easier to explore verified professionals alongside
                structured, self-paced educational programmes in one clear place.
              </Text>
              <p className="pt-1 font-[family-name:var(--ph-font-display)] text-[15px] font-semibold tracking-[0.01em] text-[var(--ph-color-soft-gold)]">
                A space to discover support. A space to learn. A space to grow.
              </p>
            </div>
            <div className="hidden lg:flex lg:items-center lg:justify-center">
              <div className="w-48">
                <PublicArtwork variant="leaf-cluster" tone="mixed" />
              </div>
            </div>
          </div>
        </div>
      </PublicSection>

      {/* 3. Different needs. One platform. (2 Pillar Cards) */}
      <PublicSection surface="pearl" spacing="md">
        <div className="mx-auto max-w-2xl text-center">
          <Heading level="h2" tone="navy">
            Different needs. One platform.
          </Heading>
          <Text tone="secondary" className="mt-3">
            Two clearly defined ways to engage, depending on what fits you right now.
          </Text>
        </div>

        <div className="mt-10 grid gap-6 md:grid-cols-2">
          <div className="relative overflow-hidden rounded-[20px] border border-[var(--ph-color-border)] bg-[var(--ph-color-surface-white)] p-7 sm:p-8 shadow-[var(--ph-shadow-card)]">
            <div className="pointer-events-none absolute right-0 bottom-0 h-28 w-28 opacity-45">
              <PublicArtwork variant="corner-wave" tone="slate" />
            </div>
            <div className="relative z-10 flex h-full flex-col justify-between gap-6">
              <div>
                <div className="inline-flex h-11 w-11 items-center justify-center rounded-xl bg-[var(--ph-ui-tint-slate-subtle)] text-[var(--ph-color-slate-blue)]">
                  <Users className="h-5 w-5" aria-hidden="true" />
                </div>
                <Heading level="h3" tone="navy" className="mt-5">
                  Professional Support
                </Heading>
                <Text tone="secondary" className="mt-3">
                  Explore practitioner profiles, review consultation services, and connect with a
                  verified mental wellness professional suited to your goals.
                </Text>
              </div>
              <div>
                <Link
                  href="/professionals"
                  className="inline-flex items-center gap-2 text-[15px] font-semibold text-[var(--ph-color-slate-blue)] transition-colors hover:text-[var(--ph-color-midnight-navy)]"
                >
                  <span>Find a Professional</span>
                  <ArrowRight className="h-4 w-4" aria-hidden="true" />
                </Link>
              </div>
            </div>
          </div>

          <div className="relative overflow-hidden rounded-[20px] border border-[var(--ph-color-border)] bg-[var(--ph-color-surface-white)] p-7 sm:p-8 shadow-[var(--ph-shadow-card)]">
            <div className="pointer-events-none absolute right-0 bottom-0 h-28 w-28 opacity-50">
              <PublicArtwork variant="corner-wave" tone="gold" />
            </div>
            <div className="relative z-10 flex h-full flex-col justify-between gap-6">
              <div>
                <div className="inline-flex h-11 w-11 items-center justify-center rounded-xl bg-[var(--ph-ui-tint-gold-subtle)] text-[var(--ph-color-midnight-navy)]">
                  <BookOpen className="h-5 w-5" aria-hidden="true" />
                </div>
                <Heading level="h3" tone="navy" className="mt-5">
                  Learning Programmes
                </Heading>
                <Text tone="secondary" className="mt-3">
                  Browse structured, self-paced mental wellness programmes created by practitioners
                  to build practical understanding and everyday skills.
                </Text>
              </div>
              <div>
                <Link
                  href="/programmes"
                  className="inline-flex items-center gap-2 text-[15px] font-semibold text-[var(--ph-color-slate-blue)] transition-colors hover:text-[var(--ph-color-midnight-navy)]"
                >
                  <span>Explore Programmes</span>
                  <ArrowRight className="h-4 w-4" aria-hidden="true" />
                </Link>
              </div>
            </div>
          </div>
        </div>
      </PublicSection>

      {/* 4. Different ways to access support and learning. */}
      <PublicSection surface="white" spacing="md">
        <div className="mx-auto max-w-2xl text-center">
          <Heading level="h2" tone="navy">
            Different ways to access support and learning.
          </Heading>
          <Text tone="secondary" className="mt-3">
            A calm, transparent flow from initial discovery to ongoing engagement.
          </Text>
        </div>

        <div className="mt-10 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
          {JOURNEY_STEPS.map((item, idx) => {
            const Icon = item.icon;
            return (
              <div
                key={item.title}
                className="relative rounded-[18px] border border-[var(--ph-color-border)] bg-[var(--ph-color-pearl)] p-6"
              >
                <div className="flex items-center justify-between">
                  <div className="inline-flex h-10 w-10 items-center justify-center rounded-xl bg-[var(--ph-color-surface-white)] text-[var(--ph-color-slate-blue)] shadow-xs">
                    <Icon className="h-5 w-5" aria-hidden="true" />
                  </div>
                  <span className="font-[family-name:var(--ph-font-display)] text-[13px] font-bold tracking-[0.08em] text-[var(--ph-color-slate-blue)]">
                    {item.step}
                  </span>
                </div>
                <Heading level="h4" tone="navy" className="mt-4">
                  {item.title}
                </Heading>
                <Text variant="supporting" tone="secondary" className="mt-2">
                  {item.description}
                </Text>
                {idx < JOURNEY_STEPS.length - 1 && (
                  <span
                    aria-hidden="true"
                    className="pointer-events-none absolute top-1/2 -right-3.5 z-10 hidden h-7 w-7 -translate-y-1/2 items-center justify-center rounded-full border border-[var(--ph-color-border)] bg-[var(--ph-color-surface-white)] text-[var(--ph-color-slate-blue)] lg:inline-flex"
                  >
                    <ArrowRight className="h-3.5 w-3.5" />
                  </span>
                )}
              </div>
            );
          })}
        </div>
      </PublicSection>

      {/* 5. Our Approach */}
      <PublicSection surface="pearl" spacing="md">
        <div className="mx-auto max-w-2xl text-center">
          <Heading level="h2" tone="navy">
            Our Approach
          </Heading>
          <Text tone="secondary" className="mt-3">
            Guided by clear principles around safety, clarity, and user respect.
          </Text>
        </div>

        <div className="mt-10 rounded-[20px] border border-[var(--ph-color-border)] bg-[var(--ph-color-surface-white)] p-6 sm:p-8 shadow-[var(--ph-shadow-card)]">
          <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-4 lg:gap-0 lg:divide-x lg:divide-[var(--ph-color-soft-gold)]/45">
            {APPROACH_PILLARS.map((pillar) => {
              const Icon = pillar.icon;
              return (
                <div key={pillar.title} className="lg:px-6 first:lg:pl-0 last:lg:pr-0">
                  <div className="inline-flex h-10 w-10 items-center justify-center rounded-xl bg-[var(--ph-ui-tint-slate-subtle)] text-[var(--ph-color-slate-blue)]">
                    <Icon className="h-5 w-5" aria-hidden="true" />
                  </div>
                  <Heading level="h4" tone="navy" className="mt-4">
                    {pillar.title}
                  </Heading>
                  <Text variant="supporting" tone="secondary" className="mt-2">
                    {pillar.description}
                  </Text>
                </div>
              );
            })}
          </div>
        </div>
      </PublicSection>

      {/* 6. Bottom Dark CTA Banner */}
      <PublicSection surface="pearl" spacing="md">
        <PublicCtaBanner
          variant="navy"
          contained={false}
          eyebrow="EXPLORE PSYCHHUB"
          title="Explore what PsychHub has to offer."
          description="See how our professional support and structured learning pathways work together, or reach out with a general platform question."
          artwork={<PublicArtwork variant="leaf-cluster" tone="mixed" />}
          actions={
            <>
              <PublicPillLink
                href="/services"
                variant="gold-on-navy"
                rightIcon={<ArrowRight className="h-4 w-4" aria-hidden="true" />}
              >
                Explore Services
              </PublicPillLink>
              <PublicPillLink
                href="/contact"
                variant="outline-white"
                rightIcon={<ArrowRight className="h-4 w-4" aria-hidden="true" />}
              >
                Contact PsychHub
              </PublicPillLink>
            </>
          }
        />
      </PublicSection>
    </PublicPageShell>
  );
}
