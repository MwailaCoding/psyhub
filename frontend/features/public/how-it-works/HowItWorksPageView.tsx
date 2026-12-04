import React from "react";
import Link from "next/link";
import { ArrowRight, Layers, ShieldCheck, Users } from "lucide-react";
import { PublicArtwork } from "@/components/public/PublicArtwork";
import { PublicPillLink } from "@/components/public/PublicCtaBanner";
import { PublicAccentPhrase, PublicHero } from "@/components/public/PublicHero";
import { PublicPageShell } from "@/components/public/PublicPageShell";
import { PublicSection } from "@/components/public/PublicSection";
import { Heading, Text } from "@/components/ui/Typography";

/**
 * PUB-08 How It Works (Minimalist Pathways) View (`/how-it-works`).
 * Preserves the calm, restrained post-feedback two-pathway composition of
 * `PUB-08_how-it-works-revised-pathways.png`, uses the canonical `PublicPageShell`
 * header/footer (fixing mockup omissions per `CONFLICT-10`), and includes a concise
 * age & eligibility baseline note (`18+` adults, `13-17` under safeguarding guidelines,
 * `<13` ineligible).
 */
export function HowItWorksPageView() {
  return (
    <PublicPageShell surface="pearl">
      {/* 1. Minimalist Split Hero */}
      <PublicHero
        eyebrow="HOW IT WORKS"
        titleLevel="h1"
        title={
          <>
            Explore support and learning{" "}
            <PublicAccentPhrase>on PsychHub.</PublicAccentPhrase>
          </>
        }
        description="Find a verified professional or enrol in a mental wellness programme."
        artwork={
          <PublicArtwork
            variant="leaf-cluster"
            framed
            tone="mixed"
            alt="PsychHub pathways botanical illustration"
          />
        }
      />

      {/* 2. Minimalist 2-Column Pathway Cards */}
      <PublicSection surface="pearl" spacing="sm">
        <div className="grid gap-5 md:grid-cols-2 lg:gap-6">
          {/* Pathway 1: Professionals */}
          <article className="ph-glass-slate ph-interactive-card relative flex flex-col justify-between overflow-hidden rounded-[20px] p-6 sm:p-8">
            <div className="pointer-events-none absolute right-2 bottom-2 h-28 w-28 opacity-55">
              <PublicArtwork variant="corner-wave" tone="slate" />
            </div>
            <div className="relative z-10 space-y-3">
              <div className="ph-glass-pill inline-flex h-12 w-12 items-center justify-center rounded-2xl text-[var(--ph-color-slate-blue)]">
                <Users className="h-6 w-6" aria-hidden="true" />
              </div>
              <Heading level="h2" tone="navy">
                Find a Professional
              </Heading>
              <Text tone="secondary" className="max-w-md">
                Connect with verified mental wellness professionals and book a service.
              </Text>
            </div>
            <div className="relative z-10 mt-6">
              <PublicPillLink
                href="/professionals"
                variant="navy"
                rightIcon={<ArrowRight className="h-4 w-4" aria-hidden="true" />}
              >
                Browse Professionals
              </PublicPillLink>
            </div>
          </article>

          {/* Pathway 2: Programmes */}
          <article className="ph-glass-gold ph-interactive-card relative flex flex-col justify-between overflow-hidden rounded-[20px] p-6 sm:p-8">
            <div className="pointer-events-none absolute right-2 bottom-2 h-28 w-28 opacity-60">
              <PublicArtwork variant="corner-wave" tone="gold" />
            </div>
            <div className="relative z-10 space-y-3">
              <div className="ph-glass-pill inline-flex h-12 w-12 items-center justify-center rounded-2xl text-[var(--ph-color-midnight-navy)]">
                <Layers className="h-6 w-6" aria-hidden="true" />
              </div>
              <Heading level="h2" tone="navy">
                Explore Programmes
              </Heading>
              <Text tone="secondary" className="max-w-md">
                Discover self-paced mental wellness programmes and start learning.
              </Text>
            </div>
            <div className="relative z-10 mt-6">
              <PublicPillLink
                href="/programmes"
                variant="navy"
                rightIcon={<ArrowRight className="h-4 w-4" aria-hidden="true" />}
              >
                Browse Programmes
              </PublicPillLink>
            </div>
          </article>
        </div>

        {/* 3. Concise Age & Eligibility Baseline Note (CONFLICT-10) */}
        <div className="ph-glass-card mt-5 flex flex-col gap-3 rounded-[16px] px-5 py-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-start gap-3">
            <ShieldCheck
              className="mt-0.5 h-5 w-5 shrink-0 text-[var(--ph-color-slate-blue)]"
              aria-hidden="true"
            />
            <Text variant="supporting" tone="secondary">
              <span className="font-semibold text-[var(--ph-color-midnight-navy)]">
                Age &amp; eligibility baseline:
              </span>{" "}
              PsychHub welcomes adults (18+) and adolescents aged 13–17 with direct self-consent
              under PsychHub safeguarding guidelines. Individuals under 13 are ineligible to create
              an account or enrol.
            </Text>
          </div>
          <Link
            href="/faqs"
            className="shrink-0 text-[13px] font-semibold text-[var(--ph-color-slate-blue)] underline underline-offset-4 hover:text-[var(--ph-color-midnight-navy)]"
          >
            Read FAQs
          </Link>
        </div>
      </PublicSection>
    </PublicPageShell>
  );
}
