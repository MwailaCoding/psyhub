import React from "react";
import Link from "next/link";
import { Calendar, RefreshCw } from "lucide-react";
import { PublicArtwork } from "@/components/public/PublicArtwork";
import { PublicAccentPhrase, PublicHero } from "@/components/public/PublicHero";
import { PublicPageShell } from "@/components/public/PublicPageShell";
import { PublicSection } from "@/components/public/PublicSection";
import { PublicStickyToc, type PublicTocItem } from "@/components/public/PublicStickyToc";
import { Alert } from "@/components/ui/Alert";
import { Heading, Text } from "@/components/ui/Typography";

interface TermsSection {
  id: string;
  label: string;
  body: React.ReactNode;
}

const TERMS_SECTIONS: readonly TermsSection[] = [
  {
    id: "introduction",
    label: "1. Introduction",
    body: (
      <p>
        Welcome to PsychHub. By browsing or using our platform, you agree to these
        Terms &amp; Policies alongside our Privacy Notice.
      </p>
    ),
  },
  {
    id: "eligibility-and-accounts",
    label: "2. Eligibility & Accounts",
    body: (
      <p>
        PsychHub is intended for adults (18+) and adolescents aged 13–17 under
        PsychHub safeguarding and direct self-consent rules. Individuals under 13 are
        not eligible to register accounts, book consultations, or enrol in programmes.
        You are responsible for safeguarding your account credentials.
      </p>
    ),
  },
  {
    id: "services",
    label: "3. Services",
    body: (
      <p>
        PsychHub offers two primary pathways: discovering verified mental wellness
        professionals for consultation services and accessing structured, self-paced
        learning programmes.
      </p>
    ),
  },
  {
    id: "professional-responsibilities",
    label: "4. Professional Responsibilities",
    body: (
      <p>
        Listed practitioners are responsible for maintaining accurate public service
        descriptions, published qualifications where shown, session availability, and
        professional standards when delivering scheduled consultations.
      </p>
    ),
  },
  {
    id: "client-and-learner-responsibilities",
    label: "5. Client & Learner Responsibilities",
    body: (
      <p>
        Users agree to provide truthful registration details, engage respectfully
        across sessions and programmes, and avoid misusing platform tools or
        harassing other community members or practitioners.
      </p>
    ),
  },
  {
    id: "bookings",
    label: "6. Bookings",
    body: (
      <p>
        Submitting a consultation request does not constitute an automatic booking
        confirmation. Appointments become confirmed only when availability and
        required platform verification steps are completed.
      </p>
    ),
  },
  {
    id: "payments",
    label: "7. Payments",
    body: (
      <p>
        Where fees apply to a consultation service or learning programme, applicable
        pricing is displayed before proceeding. Initiating checkout or payment does
        not grant access on its own; verified payment settlement is required before
        enrolment entitlement is activated.
      </p>
    ),
  },
  {
    id: "cancellation-and-refunds",
    label: "8. Cancellation & Refunds",
    body: (
      <p>
        Cancellation and refund rules are governed by the applicable terms shown at
        booking or checkout once formally published and ratified by platform policy.
      </p>
    ),
  },
  {
    id: "programmes-and-learning",
    label: "9. Programmes & Learning",
    body: (
      <p>
        Learning programmes provide structured, self-paced educational material and
        remain accessible after verified enrolment. Enrolling in a programme does
        not create a clinical relationship, and programmes do not confer academic
        certificates or professional credentials.
      </p>
    ),
  },
  {
    id: "privacy-and-confidentiality",
    label: "10. Privacy & Confidentiality",
    body: (
      <p>
        Personal information is governed by the{" "}
        <Link
          href="/privacy"
          className="font-semibold text-[var(--ph-color-slate-blue)] underline underline-offset-2"
        >
          Privacy Notice
        </Link>
        . Online sessions are not recorded by default.
      </p>
    ),
  },
  {
    id: "safeguarding-and-boundaries",
    label: "11. Safeguarding & Boundaries",
    body: (
      <p>
        PsychHub is not a medical diagnostic service, psychiatric emergency service,
        or crisis hotline. If you or someone nearby faces immediate danger or an
        emergency, seek urgent local emergency or healthcare support rather than
        relying on this website.
      </p>
    ),
  },
  {
    id: "platform-limitations",
    label: "12. Platform Limitations",
    body: (
      <p>
        PsychHub works to keep directory listings, programme content, and scheduling
        services reliable, while noting that specific practitioner availability and
        external connectivity may vary.
      </p>
    ),
  },
  {
    id: "complaints-and-disputes",
    label: "13. Complaints & Disputes",
    body: (
      <p>
        Users may raise platform support concerns or conduct feedback through the
        official support and enquiry channels.
      </p>
    ),
  },
  {
    id: "restrictions-and-termination",
    label: "14. Restrictions & Termination",
    body: (
      <p>
        PsychHub reserves the right to restrict, suspend, or close accounts where
        eligibility rules (including age restrictions), safeguarding obligations, or
        acceptable-use standards are breached.
      </p>
    ),
  },
  {
    id: "changes-to-terms",
    label: "15. Changes to Terms",
    body: (
      <p>
        These Terms &amp; Policies may be revised periodically as platform
        capabilities evolve and formal legal reviews are finalised.
      </p>
    ),
  },
  {
    id: "contact-and-legal-information",
    label: "16. Contact & Legal Information",
    body: (
      <p>
        For questions about these Terms &amp; Policies, please visit our{" "}
        <Link
          href="/contact"
          className="font-semibold text-[var(--ph-color-slate-blue)] underline underline-offset-2"
        >
          Contact Us
        </Link>{" "}
        page.
      </p>
    ),
  },
];

const TOC_ITEMS: PublicTocItem[] = TERMS_SECTIONS.map((sec) => ({
  id: sec.id,
  label: sec.label,
}));

/**
 * PUB-12 Terms & Policies View (`/terms`).
 * Faithfully reproduces `PUB-12_terms-and-policies.png` (16 numbered TOC sections,
 * gold section divider dashes, website-only reading) and enforces locked `APP-01`–`04`
 * & §8 rules without inventing legal entity names or commercial refund promises.
 */
export function TermsPageView() {
  return (
    <PublicPageShell surface="pearl">
      {/* 1. Document Header */}
      <PublicHero
        eyebrow="TERMS & POLICIES"
        titleLevel="h1"
        title={
          <>
            Terms &amp; <PublicAccentPhrase>Policies</PublicAccentPhrase>
          </>
        }
        description="Understand the terms that govern your use of PsychHub."
        meta={
          <div className="flex flex-wrap items-center gap-4 pt-1 text-[13px] font-medium text-[var(--ph-color-text-secondary)]">
            <span className="inline-flex items-center gap-1.5">
              <Calendar className="h-4 w-4 text-[var(--ph-color-slate-blue)]" aria-hidden="true" />
              Version: v0.1 planning baseline
            </span>
            <span className="hidden sm:inline text-[var(--ph-color-border)]">|</span>
            <span className="inline-flex items-center gap-1.5">
              <RefreshCw className="h-4 w-4 text-[var(--ph-color-slate-blue)]" aria-hidden="true" />
              Status: Pending final legal ratification
            </span>
          </div>
        }
        artwork={
          <PublicArtwork
            variant="leaf-cluster"
            tone="mixed"
            alt="PsychHub Terms and Policies botanical artwork"
          />
        }
      />

      {/* 2. 2-Column Sticky Legal Reader */}
      <PublicSection surface="pearl" spacing="md">
        <div className="grid items-start gap-8 lg:grid-cols-[280px_1fr]">
          <PublicStickyToc title="On this page" items={TOC_ITEMS} observeSections />

          <article className="rounded-[20px] border border-[var(--ph-color-border)] bg-[var(--ph-color-surface-white)] p-6 sm:p-10 shadow-[var(--ph-shadow-card)]">
            <div className="ph-prose-legal space-y-6">
              <div>
                <Heading level="h2" tone="navy" className="text-[28px]">
                  Terms &amp; Policies
                </Heading>
                <Text tone="secondary" className="mt-2">
                  These terms govern your use of PsychHub, including access to
                  professional services, programmes and related features on the platform.
                </Text>
              </div>

              <Alert variant="info" title="v0.1 Public Baseline">
                Presented for website reading. Final corporate legal details and
                ratified commercial terms remain subject to formal client sign-off.
              </Alert>

              <div className="divide-y divide-[var(--ph-color-border)] border-t border-[var(--ph-color-border)]">
                {TERMS_SECTIONS.map((section) => (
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
            </div>
          </article>
        </div>
      </PublicSection>
    </PublicPageShell>
  );
}
