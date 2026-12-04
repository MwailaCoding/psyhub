"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { Calendar, RefreshCw } from "lucide-react";
import { PublicArtwork } from "@/components/public/PublicArtwork";
import { PublicAccentPhrase, PublicHero } from "@/components/public/PublicHero";
import { PublicPageShell } from "@/components/public/PublicPageShell";
import { PublicSection } from "@/components/public/PublicSection";
import { PublicStickyToc, type PublicTocItem } from "@/components/public/PublicStickyToc";
import { Alert } from "@/components/ui/Alert";
import { Heading, Text } from "@/components/ui/Typography";
import { publicService } from "@/services";
import type { PublicPrivacyNoticeStatusDTO } from "@/types/domain";

interface LegalSection {
  id: string;
  label: string;
  body: React.ReactNode;
}

const PRIVACY_SECTIONS: readonly LegalSection[] = [
  {
    id: "introduction",
    label: "1. Introduction",
    body: (
      <p>
        PsychHub respects your privacy and handles personal data with care and
        transparency. This Privacy Notice explains what information may be collected
        when you browse the public website, create an account, request consultation
        services, or participate in self-paced learning programmes.
      </p>
    ),
  },
  {
    id: "information-we-collect",
    label: "2. Information We Collect",
    body: (
      <p>
        We collect only the information reasonably necessary to operate the platform,
        which may include account registration details (such as name, email address,
        and age-eligibility attestation), booking and enrolment records, and
        essential technical diagnostics needed for security and reliability.
      </p>
    ),
  },
  {
    id: "how-we-use-information",
    label: "3. How We Use Information",
    body: (
      <p>
        Personal data is used to provide platform access, connect users with verified
        mental wellness professionals, manage self-paced programme enrolments in My
        Learning, verify payments where applicable, and maintain platform security.
      </p>
    ),
  },
  {
    id: "public-vs-private-separation",
    label: "4. Public vs. Private Separation",
    body: (
      <p>
        Public directory listings and published programme summaries are strictly
        separated from private client and learner records. Practitioner verification
        documents, identity numbers, and private consultation or support records are
        never exposed on public website routes.
      </p>
    ),
  },
  {
    id: "age-and-adolescent-safeguarding",
    label: "5. Age & Adolescent Safeguarding",
    body: (
      <p>
        PsychHub serves adults aged 18+ and adolescents aged 13–17 with direct
        self-consent under PsychHub safeguarding guidelines. Individuals under age 13
        are ineligible to register accounts, book services, or enrol in programmes.
      </p>
    ),
  },
  {
    id: "cookies",
    label: "6. Cookies & Session Security",
    body: (
      <p>
        PsychHub uses HTTP-only, cookie-backed session authentication for signed-in
        experiences and does not store authentication tokens in browser web storage.
        Essential technical cookies keep requests secure and preserve session integrity.
      </p>
    ),
  },
  {
    id: "online-sessions-and-recording",
    label: "7. Online Sessions & Recording",
    body: (
      <p>
        Online consultations hosted on PsychHub operate with session recording
        disabled by default to protect participant confidentiality.
      </p>
    ),
  },
  {
    id: "data-sharing-and-security",
    label: "8. Data Sharing & Security",
    body: (
      <p>
        Personal information is shared only where necessary to deliver requested
        platform services (such as connecting an authenticated client with their
        chosen practitioner) or to comply with applicable legal obligations, in line
        with Kenya Data Protection Act (2019) principles.
      </p>
    ),
  },
  {
    id: "your-rights",
    label: "9. Your Rights",
    body: (
      <p>
        Subject to applicable law, you may request access to, correction of, or
        information regarding your personal data handled through the platform.
      </p>
    ),
  },
  {
    id: "privacy-contact-updates",
    label: "10. Privacy Contact & Updates",
    body: (
      <p>
        Questions about this Privacy Notice can be sent via our{" "}
        <Link
          href="/contact"
          className="font-semibold text-[var(--ph-color-slate-blue)] underline underline-offset-2"
        >
          Contact Us
        </Link>{" "}
        page. Notice updates are published on this page as approved revisions take
        effect.
      </p>
    ),
  },
];

const TOC_ITEMS: PublicTocItem[] = PRIVACY_SECTIONS.map((sec) => ({
  id: sec.id,
  label: sec.label,
}));

/**
 * PUB-11 Privacy Notice View (`/privacy`).
 * Reproduces `PUB-11_privacy-notice.png`: sticky TOC, 10 numbered sections,
 * website reading only (no PDF download), and graceful v0.1 baseline handling
 * when `/api/v1/administration/privacy-notices/active` returns `401` (`CONFLICT-15`).
 */
export function PrivacyPageView() {
  const [noticeStatus, setNoticeStatus] =
    useState<PublicPrivacyNoticeStatusDTO | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    void publicService
      .getActivePrivacyNotice({ signal: controller.signal })
      .then((res) => {
        if (!controller.signal.aborted) {
          setNoticeStatus(res.data);
        }
      })
      .catch(() => {
        // Non-blocking fallback already rendered cleanly via v0.1 baseline sections.
      });
    return () => controller.abort();
  }, []);

  const liveNotice = noticeStatus?.available ? noticeStatus.notice : null;

  return (
    <PublicPageShell surface="pearl">
      {/* 1. Document Header */}
      <PublicHero
        eyebrow="PRIVACY NOTICE"
        titleLevel="h1"
        title={
          <>
            Your privacy <PublicAccentPhrase>matters.</PublicAccentPhrase>
          </>
        }
        description="Learn how PsychHub collects, uses, protects, and separates public and private data across the platform."
        meta={
          <div className="flex flex-wrap items-center gap-4 pt-1 text-[13px] font-medium text-[var(--ph-color-text-secondary)]">
            <span className="inline-flex items-center gap-1.5">
              <Calendar className="h-4 w-4 text-[var(--ph-color-slate-blue)]" aria-hidden="true" />
              {liveNotice
                ? `Effective: ${liveNotice.effective_date}`
                : "Status: v0.1 planning baseline"}
            </span>
            <span className="hidden sm:inline text-[var(--ph-color-border)]">|</span>
            <span className="inline-flex items-center gap-1.5">
              <RefreshCw className="h-4 w-4 text-[var(--ph-color-slate-blue)]" aria-hidden="true" />
              {liveNotice
                ? `Version: ${liveNotice.version_label}`
                : "Pending final legal publication sign-off"}
            </span>
          </div>
        }
        artwork={
          <PublicArtwork
            variant="leaf-cluster"
            tone="mixed"
            alt="PsychHub Privacy Notice botanical artwork"
          />
        }
      />

      {/* 2. 2-Column Sticky Reader */}
      <PublicSection surface="pearl" spacing="md">
        <div className="grid items-start gap-8 lg:grid-cols-[280px_1fr]">
          <PublicStickyToc title="On this page" items={TOC_ITEMS} observeSections />

          <article className="rounded-[20px] border border-[var(--ph-color-border)] bg-[var(--ph-color-surface-white)] p-6 sm:p-10 shadow-[var(--ph-shadow-card)]">
            <div className="ph-prose-legal space-y-6">
              <div>
                <Heading level="h2" tone="navy" className="text-[28px]">
                  Privacy Notice
                </Heading>
                <Text tone="secondary" className="mt-2">
                  This document explains PsychHub&apos;s privacy safeguards for public
                  website visitors, clients, and learners. Website reading format.
                </Text>
              </div>

              {!liveNotice && (
                <Alert variant="info" title="Baseline public reading notice">
                  Displaying the v0.1 public website baseline notice while live
                  privacy-version administration remains restricted to signed-in
                  sessions.
                </Alert>
              )}

              {liveNotice ? (
                <div className="whitespace-pre-line border-t border-[var(--ph-color-border)] pt-6 text-[15px] leading-relaxed text-[var(--ph-color-text-secondary)]">
                  {liveNotice.content}
                </div>
              ) : (
                <div className="divide-y divide-[var(--ph-color-border)] border-t border-[var(--ph-color-border)]">
                  {PRIVACY_SECTIONS.map((section) => (
                    <section
                      key={section.id}
                      id={section.id}
                      className="scroll-mt-24 py-6 first:pt-6 last:pb-0"
                    >
                      <div className="flex items-center gap-3">
                        <Heading level="h3" tone="navy" className="text-[20px]">
                          {section.label}
                        </Heading>
                        <span
                          aria-hidden="true"
                          className="h-[2px] w-8 rounded-full bg-[var(--ph-color-soft-gold)]"
                        />
                      </div>
                      <div className="mt-3 text-[15px] leading-relaxed text-[var(--ph-color-text-secondary)]">
                        {section.body}
                      </div>
                    </section>
                  ))}
                </div>
              )}
            </div>
          </article>
        </div>
      </PublicSection>
    </PublicPageShell>
  );
}
