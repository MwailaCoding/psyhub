"use client";

import React from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { ArrowRight, BookOpen, Calendar, Lock, Mail, Users } from "lucide-react";
import { PublicArtwork } from "@/components/public/PublicArtwork";
import { PublicPillLink } from "@/components/public/PublicCtaBanner";
import { PublicAccentPhrase, PublicEyebrow } from "@/components/public/PublicHero";
import { PublicPageShell } from "@/components/public/PublicPageShell";
import { PublicSection } from "@/components/public/PublicSection";
import { Heading, Text } from "@/components/ui/Typography";

export interface PortalAccessNoticeViewProps {
  mode: "login" | "register";
}

/**
 * Calm pre-portal gateway for `/login` and `/register`.
 * Prevents top-navbar Auth CTAs and service/programme transitions from hitting 404
 * while full Client & Practitioner Portal authentication is completed in `PH-FE-003`.
 * Never fakes authentication or collects credentials into a non-functional form.
 */
export function PortalAccessNoticeView({ mode }: PortalAccessNoticeViewProps) {
  const searchParams = useSearchParams();
  const intent = searchParams.get("intent");
  const action = searchParams.get("action");
  const serviceId = searchParams.get("serviceId");
  const nextPath = searchParams.get("next");

  const isProfessionalIntent = intent === "professional";
  const isEnrolIntent = action === "enrol";
  const isServiceIntent = Boolean(serviceId);

  let eyebrow = mode === "login" ? "MEMBER ACCESS" : "CREATE ACCOUNT";
  let titlePrefix = mode === "login" ? "Portal sign-in opens" : "Account registration opens";
  let titleAccent = "soon.";
  let description =
    "Client and practitioner accounts are part of our upcoming PsychHub Portal release. While portal sign-in is being prepared, you can browse practitioners, explore learning programmes, or send our team a question.";

  if (isProfessionalIntent) {
    eyebrow = "FOR PRACTITIONERS";
    titlePrefix = "Practitioner onboarding is";
    titleAccent = "opening soon.";
    description =
      "Applications for mental wellness practitioners and course creators open with the Practitioner Portal release. Reach out via our Contact page if you would like to share an initial enquiry with our team.";
  } else if (isEnrolIntent) {
    eyebrow = "PROGRAMME ENROLMENT";
    titlePrefix = "Learner enrolment opens with the";
    titleAccent = "Client Portal.";
    description =
      "You can already review course modules and sample previews on the public site. Enrolment and progress tracking in My Learning will activate once member sign-in goes live.";
  } else if (isServiceIntent) {
    eyebrow = "APPOINTMENT REQUESTS";
    titlePrefix = "Session booking opens with the";
    titleAccent = "Client Portal.";
    description =
      "You can browse practitioner profiles, durations, and consultation fees freely right now. Online appointment booking activates alongside Client Portal authentication.";
  }

  return (
    <PublicPageShell surface="pearl">
      <PublicSection surface="pearl" spacing="md" className="ph-hero-wash">
        <div className="mx-auto max-w-4xl">
          <div className="ph-glass-card relative overflow-hidden rounded-[24px] p-7 sm:p-10">
            <div className="pointer-events-none absolute -right-10 -bottom-10 hidden h-56 w-56 opacity-25 md:block">
              <PublicArtwork variant="hero-horizon" />
            </div>

            <div className="relative z-10 max-w-2xl space-y-4">
              <PublicEyebrow>{eyebrow}</PublicEyebrow>

              <Heading level="h1" tone="navy">
                {titlePrefix}{" "}
                <PublicAccentPhrase>{titleAccent}</PublicAccentPhrase>
              </Heading>

              <Text tone="secondary" className="text-[16px] leading-relaxed">
                {description}
              </Text>

              <div className="ph-glass-slate flex items-start gap-3 rounded-[16px] p-4 text-[14px] text-[var(--ph-color-text-primary)]">
                <Lock
                  className="mt-0.5 h-5 w-5 shrink-0 text-[var(--ph-color-slate-blue)]"
                  aria-hidden="true"
                />
                <div className="space-y-1">
                  <p className="font-semibold text-[var(--ph-color-midnight-navy)]">
                    Privacy-first sign-in architecture
                  </p>
                  <p className="text-[13px] text-[var(--ph-color-text-secondary)]">
                    Member sessions will use secure HTTP-only cookies without storing access tokens
                    in browser web storage.
                  </p>
                </div>
              </div>

              {nextPath && (
                <p className="text-[13px] text-[var(--ph-color-text-secondary)]">
                  Return to where you left off:{" "}
                  <Link
                    href={nextPath.startsWith("/") ? nextPath : "/"}
                    className="font-semibold text-[var(--ph-color-slate-blue)] underline underline-offset-4 hover:text-[var(--ph-color-midnight-navy)]"
                  >
                    Back to previous page
                  </Link>
                </p>
              )}

              <div className="flex flex-wrap items-center gap-3 pt-2">
                {isProfessionalIntent ? (
                  <PublicPillLink
                    href="/contact"
                    variant="navy"
                    leftIcon={<Mail className="h-4 w-4" aria-hidden="true" />}
                  >
                    Contact PsychHub
                  </PublicPillLink>
                ) : (
                  <PublicPillLink
                    href="/professionals"
                    variant="navy"
                    leftIcon={<Users className="h-4 w-4" aria-hidden="true" />}
                    rightIcon={<ArrowRight className="h-4 w-4" aria-hidden="true" />}
                  >
                    Explore Professionals
                  </PublicPillLink>
                )}

                <PublicPillLink
                  href="/programmes"
                  variant="outline-navy"
                  leftIcon={<BookOpen className="h-4 w-4" aria-hidden="true" />}
                >
                  Browse Programmes
                </PublicPillLink>
              </div>
            </div>
          </div>

          <div className="mt-5 grid gap-4 sm:grid-cols-2">
            <Link
              href="/how-it-works"
              className="ph-glass-card ph-interactive-card flex items-center justify-between rounded-[18px] p-5"
            >
              <div className="flex items-center gap-3.5">
                <div className="ph-glass-slate flex h-10 w-10 items-center justify-center rounded-xl text-[var(--ph-color-slate-blue)]">
                  <Calendar className="h-5 w-5" aria-hidden="true" />
                </div>
                <div>
                  <p className="font-[family-name:var(--ph-font-display)] text-[15px] font-semibold text-[var(--ph-color-midnight-navy)]">
                    How PsychHub Works
                  </p>
                  <p className="text-[13px] text-[var(--ph-color-text-secondary)]">
                    See pathways and age eligibility
                  </p>
                </div>
              </div>
              <ArrowRight className="h-4 w-4 text-[var(--ph-color-slate-blue)]" aria-hidden="true" />
            </Link>

            <Link
              href="/faqs"
              className="ph-glass-card ph-interactive-card flex items-center justify-between rounded-[18px] p-5"
            >
              <div className="flex items-center gap-3.5">
                <div className="ph-glass-gold flex h-10 w-10 items-center justify-center rounded-xl text-[var(--ph-color-midnight-navy)]">
                  <Mail className="h-5 w-5" aria-hidden="true" />
                </div>
                <div>
                  <p className="font-[family-name:var(--ph-font-display)] text-[15px] font-semibold text-[var(--ph-color-midnight-navy)]">
                    Common Questions
                  </p>
                  <p className="text-[13px] text-[var(--ph-color-text-secondary)]">
                    Answers on privacy and sessions
                  </p>
                </div>
              </div>
              <ArrowRight className="h-4 w-4 text-[var(--ph-color-slate-blue)]" aria-hidden="true" />
            </Link>
          </div>
        </div>
      </PublicSection>
    </PublicPageShell>
  );
}
