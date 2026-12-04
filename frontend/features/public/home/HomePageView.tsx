import React from "react";
import Link from "next/link";
import {
  ArrowRight,
  BarChart2,
  BookOpen,
  Calendar,
  Heart,
  Lock,
  MousePointerClick,
  PlayCircle,
  Search,
  ShieldCheck,
  UserCheck,
  Users,
  Video,
} from "lucide-react";
import { Container } from "@/components/layout/Container";
import { PublicAccordion, type PublicAccordionItem } from "@/components/public/PublicAccordion";
import { PublicArtwork } from "@/components/public/PublicArtwork";
import { PublicCtaBanner, PublicPillLink } from "@/components/public/PublicCtaBanner";
import { PublicAccentPhrase, PublicHero } from "@/components/public/PublicHero";
import { PublicPageShell } from "@/components/public/PublicPageShell";
import { PublicSection } from "@/components/public/PublicSection";
import { Heading, Text } from "@/components/ui/Typography";

const HOMEPAGE_FAQ_ITEMS: PublicAccordionItem[] = [
  {
    id: "home-faq-1",
    title: "How do I find the right professional for me?",
    content: (
      <p>
        Browse the{" "}
        <Link
          href="/professionals"
          className="font-semibold text-[var(--ph-color-slate-blue)] underline underline-offset-2 hover:text-[var(--ph-color-midnight-navy)]"
        >
          Professional Directory
        </Link>{" "}
        to explore verified practitioners, view their areas of focus, review available consultation
        services, and select an option that suits your goals.
      </p>
    ),
  },
  {
    id: "home-faq-2",
    title: "Are the programmes self-paced?",
    content: (
      <p>
        Yes. PsychHub learning programmes are designed so you can enrol and progress through
        structured modules and practical resources at your own pace. Explore available options in{" "}
        <Link
          href="/programmes"
          className="font-semibold text-[var(--ph-color-slate-blue)] underline underline-offset-2 hover:text-[var(--ph-color-midnight-navy)]"
        >
          Programmes
        </Link>
        .
      </p>
    ),
  },
  {
    id: "home-faq-3",
    title: "Is my information kept private?",
    content: (
      <p>
        Protecting your privacy is foundational to PsychHub. Account and personal information are
        handled in line with our{" "}
        <Link
          href="/privacy"
          className="font-semibold text-[var(--ph-color-slate-blue)] underline underline-offset-2 hover:text-[var(--ph-color-midnight-navy)]"
        >
          Privacy Notice
        </Link>{" "}
        and platform safeguarding standards, and live sessions are not recorded.
      </p>
    ),
  },
];

const TRUST_PILLARS = [
  {
    icon: ShieldCheck,
    title: "Verified professionals",
    description: "Qualified and vetted.",
  },
  {
    icon: Lock,
    title: "Your privacy matters",
    description: "Confidential and secure.",
  },
  {
    icon: Users,
    title: "Respect and inclusion",
    description: "A welcoming space for all.",
  },
  {
    icon: Heart,
    title: "Quality experience",
    description: "Support and learning you can rely on.",
  },
] as const;

const PROFESSIONAL_STEPS = [
  {
    icon: Search,
    text: "1. Find a professional that fits your needs.",
  },
  {
    icon: Calendar,
    text: "2. Choose a session time and book.",
  },
  {
    icon: Video,
    text: "3. Meet online and get the support you need.",
  },
] as const;

const PROGRAMME_STEPS = [
  {
    icon: PlayCircle,
    text: "1. Browse available programmes.",
  },
  {
    icon: MousePointerClick,
    text: "2. Enrol and learn at your own pace.",
  },
  {
    icon: BarChart2,
    text: "3. Build practical skills for everyday wellbeing.",
  },
] as const;

/**
 * PUB-01 Homepage View (`/`).
 * Faithfully reproduces the 7-band condensed approved mockup (`PUB-01_homepage.png`)
 * with WCAG 2.2 AA contrast (`CONFLICT-06`), shared public shell, and zero fabricated
 * dynamic carousels (`CONFLICT-07`).
 */
export function HomePageView() {
  return (
    <PublicPageShell surface="pearl">
      {/* Band 1: Asymmetric Split Hero */}
      <PublicHero
        eyebrow="LEARN • CONNECT • THRIVE"
        titleLevel="display"
        title={
          <>
            Your mental wellbeing{" "}
            <PublicAccentPhrase>deserves space.</PublicAccentPhrase>
          </>
        }
        description="Discover professional support and learning experiences that help you navigate life, understand yourself and grow."
        actions={
          <div className="flex w-full flex-col items-start gap-3">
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
            <Link
              href="/how-it-works"
              className="inline-flex items-center gap-1.5 pt-1 text-[14px] font-semibold text-[var(--ph-color-slate-blue)] underline underline-offset-4 transition-colors hover:text-[var(--ph-color-midnight-navy)]"
            >
              <span>How PsychHub Works</span>
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </Link>
          </div>
        }
        artwork={
          <PublicArtwork
            variant="hero-profile"
            alt="PsychHub botanical profile illustration"
          />
        }
      />

      {/* Band 2: What is PsychHub? (2-Column Pillar Cards) */}
      <PublicSection surface="pearl" spacing="md">
        <div className="mx-auto max-w-3xl text-center">
          <div className="flex items-center justify-center gap-4">
            <span
              aria-hidden="true"
              className="hidden h-[1.5px] flex-1 max-w-[140px] bg-[var(--ph-color-soft-gold)] sm:block"
            />
            <Heading level="h2" tone="navy">
              What is PsychHub?
            </Heading>
            <span
              aria-hidden="true"
              className="hidden h-[1.5px] flex-1 max-w-[140px] bg-[var(--ph-color-soft-gold)] sm:block"
            />
          </div>
          <Text
            variant="body"
            tone="secondary"
            className="mt-3 text-[15px] sm:text-[16px]"
          >
            A digital mental wellness platform that brings together professional support and
            practical learning, so you can get the care you need and build everyday wellbeing, all
            in one place.
          </Text>
        </div>

        <div className="mt-8 grid grid-cols-1 gap-6 md:grid-cols-2">
          {/* Pillar 1: Professional Support */}
          <div className="relative overflow-hidden rounded-[var(--ph-radius-xl)] border border-[var(--ph-ui-tint-slate-border)] bg-[var(--ph-ui-tint-slate-bg)] p-6 sm:p-8 shadow-[var(--ph-ui-shadow-sm)]">
            <div className="pointer-events-none absolute right-0 bottom-0 w-44 opacity-80">
              <PublicArtwork variant="corner-wave" tone="slate" />
            </div>
            <div className="relative z-10 flex items-start gap-4">
              <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-[var(--ph-radius-md)] bg-[var(--ph-color-surface-white)] text-[var(--ph-color-midnight-navy)] border border-[var(--ph-color-border)]">
                <Users className="h-6 w-6" aria-hidden="true" />
              </div>
              <div className="flex flex-col items-start gap-2.5">
                <Heading level="h3" tone="navy">
                  Professional Support
                </Heading>
                <Text variant="body" tone="secondary" className="text-[15px]">
                  Connect with verified mental wellness professionals for counselling, therapy and
                  guidance.
                </Text>
                <div className="pt-2">
                  <PublicPillLink
                    href="/professionals"
                    variant="navy"
                    size="md"
                    rightIcon={<ArrowRight className="h-4 w-4" aria-hidden="true" />}
                  >
                    Find a Professional
                  </PublicPillLink>
                </div>
              </div>
            </div>
          </div>

          {/* Pillar 2: Learning Programmes */}
          <div className="relative overflow-hidden rounded-[var(--ph-radius-xl)] border border-[var(--ph-ui-tint-gold-border)] bg-[var(--ph-ui-tint-gold-bg)] p-6 sm:p-8 shadow-[var(--ph-ui-shadow-sm)]">
            <div className="pointer-events-none absolute right-0 bottom-0 w-44 opacity-80">
              <PublicArtwork variant="corner-wave" tone="gold" />
            </div>
            <div className="relative z-10 flex items-start gap-4">
              <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-[var(--ph-radius-md)] bg-[var(--ph-color-surface-white)] text-[var(--ph-color-midnight-navy)] border border-[var(--ph-ui-tint-gold-border)]">
                <BookOpen className="h-6 w-6" aria-hidden="true" />
              </div>
              <div className="flex flex-col items-start gap-2.5">
                <Heading level="h3" tone="navy">
                  Learning Programmes
                </Heading>
                <Text variant="body" tone="secondary" className="text-[15px]">
                  Explore self-paced and guided programmes to build skills, improve wellbeing and
                  support your growth.
                </Text>
                <div className="pt-2">
                  <PublicPillLink
                    href="/programmes"
                    variant="navy"
                    size="md"
                    rightIcon={<ArrowRight className="h-4 w-4" aria-hidden="true" />}
                  >
                    Explore Programmes
                  </PublicPillLink>
                </div>
              </div>
            </div>
          </div>
        </div>
      </PublicSection>

      {/* Band 3: How PsychHub Works (2-Column 3-Step Visual Strips) */}
      <PublicSection surface="pearl" spacing="md">
        <div className="mx-auto max-w-2xl text-center">
          <Heading level="h2" tone="navy">
            How PsychHub Works
          </Heading>
          <Text variant="body" tone="secondary" className="mt-2">
            Get support or learn at your own pace in a few simple steps.
          </Text>
        </div>

        <div className="mt-8 grid grid-cols-1 gap-6 lg:grid-cols-2">
          {/* Get Professional Support Steps */}
          <div className="rounded-[var(--ph-radius-xl)] border border-[var(--ph-ui-tint-slate-border)] bg-[var(--ph-ui-tint-slate-bg)] px-5 pb-6 pt-5 shadow-[var(--ph-ui-shadow-sm)]">
            <div className="flex justify-center">
              <span className="inline-flex items-center rounded-full bg-[var(--ph-color-slate-blue)] px-5 py-1.5 text-[13px] font-semibold text-[var(--ph-color-surface-white)]">
                Get Professional Support
              </span>
            </div>
            <div className="mt-5 grid grid-cols-1 gap-4 sm:grid-cols-3">
              {PROFESSIONAL_STEPS.map((step, idx) => {
                const Icon = step.icon;
                return (
                  <div
                    key={step.text}
                    className="relative flex flex-col items-center text-center"
                  >
                    <div className="flex h-11 w-11 items-center justify-center rounded-full bg-[var(--ph-color-surface-white)] text-[var(--ph-color-midnight-navy)] border border-[var(--ph-color-border)]">
                      <Icon className="h-5 w-5" aria-hidden="true" />
                    </div>
                    <p className="mt-3 text-[13px] font-medium leading-snug text-[var(--ph-color-text-primary)]">
                      {step.text}
                    </p>
                    {idx < PROFESSIONAL_STEPS.length - 1 && (
                      <ArrowRight
                        className="hidden sm:block absolute top-3.5 -right-3.5 h-4 w-4 text-[var(--ph-color-slate-blue)]"
                        aria-hidden="true"
                      />
                    )}
                  </div>
                );
              })}
            </div>
          </div>

          {/* Explore Programmes Steps */}
          <div className="rounded-[var(--ph-radius-xl)] border border-[var(--ph-ui-tint-gold-border)] bg-[var(--ph-ui-tint-gold-bg)] px-5 pb-6 pt-5 shadow-[var(--ph-ui-shadow-sm)]">
            <div className="flex justify-center">
              <span className="inline-flex items-center rounded-full bg-[var(--ph-color-soft-gold)] px-5 py-1.5 text-[13px] font-semibold text-[var(--ph-color-midnight-navy)]">
                Explore Programmes
              </span>
            </div>
            <div className="mt-5 grid grid-cols-1 gap-4 sm:grid-cols-3">
              {PROGRAMME_STEPS.map((step, idx) => {
                const Icon = step.icon;
                return (
                  <div
                    key={step.text}
                    className="relative flex flex-col items-center text-center"
                  >
                    <div className="flex h-11 w-11 items-center justify-center rounded-full bg-[var(--ph-color-surface-white)] text-[var(--ph-color-midnight-navy)] border border-[var(--ph-ui-tint-gold-border)]">
                      <Icon className="h-5 w-5" aria-hidden="true" />
                    </div>
                    <p className="mt-3 text-[13px] font-medium leading-snug text-[var(--ph-color-text-primary)]">
                      {step.text}
                    </p>
                    {idx < PROGRAMME_STEPS.length - 1 && (
                      <ArrowRight
                        className="hidden sm:block absolute top-3.5 -right-3.5 h-4 w-4 text-[var(--ph-color-slate-blue)]"
                        aria-hidden="true"
                      />
                    )}
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      </PublicSection>

      {/* Band 4: Trust Strip (A safe and trusted space) */}
      <PublicSection surface="pearl" spacing="sm">
        <div className="rounded-[var(--ph-radius-lg)] border border-[var(--ph-color-border)] bg-[var(--ph-color-surface-white)] px-6 py-6 shadow-[var(--ph-ui-shadow-sm)]">
          <div className="grid grid-cols-1 items-center gap-6 lg:grid-cols-12">
            <div className="lg:col-span-3 lg:border-r lg:border-[var(--ph-color-soft-gold)] lg:pr-5">
              <Heading level="h3" tone="navy" className="text-[22px]">
                A safe and trusted space
              </Heading>
            </div>
            <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:col-span-9 lg:grid-cols-4">
              {TRUST_PILLARS.map((item) => {
                const Icon = item.icon;
                return (
                  <div key={item.title} className="flex flex-col items-start gap-1.5">
                    <Icon
                      className="h-5 w-5 text-[var(--ph-color-midnight-navy)]"
                      aria-hidden="true"
                    />
                    <p className="text-[14px] font-semibold text-[var(--ph-color-midnight-navy)]">
                      {item.title}
                    </p>
                    <p className="text-[13px] text-[var(--ph-color-text-secondary)]">
                      {item.description}
                    </p>
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      </PublicSection>

      {/* Band 5: FAQ Preview (Asymmetric 2-Column) */}
      <PublicSection surface="pearl" spacing="md">
        <div className="grid grid-cols-1 items-start gap-8 lg:grid-cols-12">
          <div className="relative lg:col-span-5">
            <Heading level="h2" tone="navy">
              Frequently Asked Questions
            </Heading>
            <Text variant="body" tone="secondary" className="mt-2.5 max-w-sm">
              Quick answers to common questions about PsychHub.
            </Text>
            <Link
              href="/faqs"
              className="mt-4 inline-flex items-center gap-1.5 text-[14px] font-semibold text-[var(--ph-color-midnight-navy)] hover:text-[var(--ph-color-slate-blue)] hover:underline"
            >
              <span>View all FAQs</span>
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </Link>
            <div className="pointer-events-none mt-4 hidden w-36 opacity-70 lg:block">
              <PublicArtwork variant="leaf-cluster" />
            </div>
          </div>

          <div className="lg:col-span-7 lg:border-l-[2px] lg:border-[var(--ph-color-soft-gold)] lg:pl-6">
            <PublicAccordion
              mode="single"
              iconVariant="plus-minus"
              items={HOMEPAGE_FAQ_ITEMS}
            />
          </div>
        </div>
      </PublicSection>

      {/* Band 6: Join PsychHub as a Professional Dark Navy Banner */}
      <section className="pb-14 pt-2 sm:pb-16">
        <Container>
          <PublicCtaBanner
            variant="navy"
            contained={false}
            showDividerRule
            icon={<UserCheck className="h-6 w-6" aria-hidden="true" />}
            artwork={<PublicArtwork variant="leaf-cluster" />}
            title="Join PsychHub as a Professional"
            description="Are you a qualified mental wellness professional? Join our platform to expand your reach, grow your practice and make a meaningful impact."
            actions={
              <PublicPillLink
                href="/register?intent=professional"
                variant="gold-on-navy"
                rightIcon={<ArrowRight className="h-4 w-4" aria-hidden="true" />}
              >
                Apply to Join
              </PublicPillLink>
            }
          />
        </Container>
      </section>
    </PublicPageShell>
  );
}
