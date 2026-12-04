"use client";

import React, { useMemo, useState } from "react";
import { ArrowRight, HelpCircle, Layers, Lock, ShieldCheck, Users } from "lucide-react";
import { PublicAccordion, type PublicAccordionItem } from "@/components/public/PublicAccordion";
import { PublicArtwork } from "@/components/public/PublicArtwork";
import { PublicCtaBanner, PublicPillLink } from "@/components/public/PublicCtaBanner";
import { PublicAccentPhrase, PublicHero } from "@/components/public/PublicHero";
import { PublicPageShell } from "@/components/public/PublicPageShell";
import { PublicSearchBar } from "@/components/public/PublicSearchBar";
import { PublicSection } from "@/components/public/PublicSection";
import { PublicStateBanner } from "@/components/public/PublicStateBanner";
import { Button } from "@/components/ui/Button";
import { Select } from "@/components/ui/Select";
import { Heading, Text } from "@/components/ui/Typography";
import { cn } from "@/lib/utils/cn";
import type { PublicFaqCategorySlug, PublicFaqItemDTO } from "@/types/domain";

interface FaqCategoryConfig {
  slug: PublicFaqCategorySlug;
  label: string;
  description: string;
  icon: React.ComponentType<{ className?: string }>;
}

const FAQ_CATEGORIES: readonly FaqCategoryConfig[] = [
  {
    slug: "general",
    label: "General / About PsychHub",
    description: "Overview of PsychHub, how the platform works, and non-emergency scope.",
    icon: HelpCircle,
  },
  {
    slug: "professional-support",
    label: "Professional Support",
    description: "Finding verified practitioners, services, and requesting consultations.",
    icon: Users,
  },
  {
    slug: "learning-programmes",
    label: "Learning Programmes",
    description: "Self-paced structure, free previews, and My Learning access.",
    icon: Layers,
  },
  {
    slug: "account-access",
    label: "Account & Access",
    description: "Eligibility by age (13+ baseline), signing in, and managing access.",
    icon: ShieldCheck,
  },
  {
    slug: "payments-billing",
    label: "Payments & Billing",
    description: "Published pricing transparency and payment verification rules.",
    icon: Layers,
  },
  {
    slug: "privacy-security",
    label: "Privacy & Security",
    description: "Data boundaries, session privacy, and safeguarding principles.",
    icon: Lock,
  },
];

/**
 * Approved v0.1 baseline FAQs aligned with `PUB-09_faqs.png` and locked product rules
 * (`CONFLICT-11`, `CONFLICT-14`, `CONFLICT-15`; zero invented SLA times or refund promises).
 */
export const BASELINE_PUBLIC_FAQS: readonly PublicFaqItemDTO[] = [
  {
    id: "faq-gen-1",
    category: "general",
    question: "What is PsychHub?",
    answer:
      "PsychHub is a digital mental wellness platform that brings together verified mental wellness professionals and structured, self-paced learning programmes in one accessible space.",
  },
  {
    id: "faq-gen-2",
    category: "general",
    question: "Is PsychHub an emergency or crisis response service?",
    answer:
      "No. PsychHub is designed for planned professional support and self-paced educational learning. It does not provide emergency response, crisis intervention, or medical diagnoses.",
  },
  {
    id: "faq-prof-1",
    category: "professional-support",
    question: "How do I find the right professional on PsychHub?",
    answer:
      "Visit Find a Professional to search practitioners, view available practice details, and inspect the consultation services each practitioner lists on their profile.",
  },
  {
    id: "faq-prof-2",
    category: "professional-support",
    question: "Does sending a booking request automatically confirm my session?",
    answer:
      "No. Submitting an appointment request starts the scheduling workflow. A consultation is confirmed only after required verification and booking confirmation steps are completed.",
  },
  {
    id: "faq-prog-1",
    category: "learning-programmes",
    question: "Are PsychHub learning programmes self-paced?",
    answer:
      "Yes. Published learning programmes are structured into modules and lessons that you can follow at your own pace once enrolled.",
  },
  {
    id: "faq-prog-2",
    category: "learning-programmes",
    question: "Does enrolling in a programme create a clinical relationship with the author?",
    answer:
      "No. Self-paced learning programmes provide structured educational content only and do not establish a clinical or therapeutic relationship with the creator.",
  },
  {
    id: "faq-prog-3",
    category: "learning-programmes",
    question: "Can I preview a programme before enrolling?",
    answer:
      "Where a programme creator marks individual lessons as free previews, you can inspect those sample lessons directly from the Programme Detail curriculum.",
  },
  {
    id: "faq-acc-1",
    category: "account-access",
    question: "Who is eligible to register and use PsychHub?",
    answer:
      "PsychHub supports adults (18+) and adolescents aged 13–17 under PsychHub safeguarding and direct self-consent guidelines. Individuals under 13 are ineligible to create accounts or enrol.",
  },
  {
    id: "faq-acc-2",
    category: "account-access",
    question: "Do I need an account to browse professionals or programmes?",
    answer:
      "No. You can explore the Professional Directory, individual practitioner profiles, and the Programmes Catalogue without signing in. An account is required when you choose a service or enrol.",
  },
  {
    id: "faq-pay-1",
    category: "payments-billing",
    question: "How does programme and service pricing work?",
    answer:
      "Each listed professional consultation service and published learning programme displays its applicable currency and fee (or Free status) clearly before you proceed.",
  },
  {
    id: "faq-pay-2",
    category: "payments-billing",
    question: "When is paid programme access activated?",
    answer:
      "Initiating payment does not immediately unlock a paid programme. Access is granted in My Learning only after enrolment and verified payment confirmation are recorded.",
  },
  {
    id: "faq-priv-1",
    category: "privacy-security",
    question: "Are online sessions recorded?",
    answer:
      "No. Live online sessions on PsychHub are designed with privacy in mind and recording is disabled by default.",
  },
  {
    id: "faq-priv-2",
    category: "privacy-security",
    question: "How is my personal and account data protected?",
    answer:
      "PsychHub separates public directory information from private account records and uses cookie-backed session handling rather than browser local storage for authentication.",
  },
];

/**
 * PUB-09 FAQs View (`/faqs`).
 * Faithfully follows `PUB-09_faqs.png` + `CONFLICT-11`:
 * - Prominent global FAQ search across all 6 categories simultaneously.
 * - Strictly single-open accordion (`mode="single"`).
 * - Responsive mobile category selector.
 */
export function FaqsPageView() {
  const [selectedCategory, setSelectedCategory] =
    useState<PublicFaqCategorySlug>("general");
  const [searchInput, setSearchInput] = useState("");

  const trimmedQuery = searchInput.trim().toLowerCase();
  const isSearching = trimmedQuery.length > 0;

  const filteredFaqs = useMemo(() => {
    if (isSearching) {
      return BASELINE_PUBLIC_FAQS.filter(
        (faq) =>
          faq.question.toLowerCase().includes(trimmedQuery) ||
          faq.answer.toLowerCase().includes(trimmedQuery),
      );
    }
    return BASELINE_PUBLIC_FAQS.filter(
      (faq) => faq.category === selectedCategory,
    );
  }, [isSearching, selectedCategory, trimmedQuery]);

  const activeCategoryMeta = useMemo(
    () =>
      FAQ_CATEGORIES.find((cat) => cat.slug === selectedCategory) ??
      FAQ_CATEGORIES[0],
    [selectedCategory],
  );

  const accordionItems = useMemo<PublicAccordionItem[]>(
    () =>
      filteredFaqs.map((faq) => ({
        id: faq.id,
        title: faq.question,
        content: <p>{faq.answer}</p>,
      })),
    [filteredFaqs],
  );

  return (
    <PublicPageShell surface="pearl">
      {/* 1. Split Hero + Global FAQ Search */}
      <PublicHero
        eyebrow="FREQUENTLY ASKED QUESTIONS"
        titleLevel="h1"
        title={
          <>
            Got questions?{" "}
            <PublicAccentPhrase>We&apos;ve got answers.</PublicAccentPhrase>
          </>
        }
        description="Explore clear answers about finding a professional, enrolling in self-paced programmes, account eligibility, and privacy."
        artwork={
          <PublicArtwork
            variant="leaf-cluster"
            framed
            tone="mixed"
            alt="PsychHub FAQ botanical illustration"
          />
        }
        searchBar={
          <PublicSearchBar
            value={searchInput}
            onChange={setSearchInput}
            onSubmit={(val) => setSearchInput(val)}
            onClear={() => setSearchInput("")}
            placeholder="Search all questions and answers..."
            label="Search frequently asked questions"
            buttonLabel="Search FAQs"
          />
        }
      />

      {/* 2. 2-Column FAQ Workspace */}
      <PublicSection surface="pearl" spacing="md">
        <div className="grid items-start gap-8 lg:grid-cols-[280px_1fr]">
          {/* Desktop Category Sidebar */}
          <aside className="hidden lg:block rounded-[20px] border border-[var(--ph-color-border)] bg-[var(--ph-color-surface-white)] p-5 shadow-[var(--ph-shadow-card)]">
            <Heading level="h3" tone="navy" className="text-[16px] px-2">
              Browse by category
            </Heading>
            <nav aria-label="FAQ categories" className="mt-4 space-y-1.5">
              {FAQ_CATEGORIES.map((category) => {
                const Icon = category.icon;
                const active = !isSearching && selectedCategory === category.slug;
                return (
                  <button
                    key={category.slug}
                    type="button"
                    onClick={() => {
                      setSearchInput("");
                      setSelectedCategory(category.slug);
                    }}
                    className={cn(
                      "flex w-full items-center gap-3 rounded-xl px-3.5 py-2.5 text-left text-[14px] font-medium transition-colors",
                      active
                        ? "border-l-[3px] border-[var(--ph-color-soft-gold)] bg-[var(--ph-ui-tint-slate-subtle)] font-semibold text-[var(--ph-color-midnight-navy)]"
                        : "text-[var(--ph-color-text-secondary)] hover:bg-[var(--ph-color-pearl)] hover:text-[var(--ph-color-midnight-navy)]",
                    )}
                  >
                    <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                    <span>{category.label}</span>
                  </button>
                );
              })}
            </nav>
          </aside>

          {/* Main Accordion Column */}
          <div className="min-w-0 space-y-5">
            {/* Mobile / Tablet Category Selector */}
            <div className="lg:hidden">
              <label
                htmlFor="mobile-faq-category"
                className="mb-1.5 block text-[13px] font-semibold text-[var(--ph-color-midnight-navy)]"
              >
                Browse by category
              </label>
              <Select
                id="mobile-faq-category"
                value={selectedCategory}
                onChange={(e) => {
                  setSearchInput("");
                  setSelectedCategory(e.target.value as PublicFaqCategorySlug);
                }}
                options={FAQ_CATEGORIES.map((cat) => ({
                  value: cat.slug,
                  label: cat.label,
                }))}
              />
            </div>

            {/* Active Header + aria-live match announcement (`CONFLICT-11`) */}
            <div className="flex flex-wrap items-baseline justify-between gap-3">
              <div>
                <Heading level="h2" tone="navy" className="text-[24px]">
                  {isSearching
                    ? `Search results for "${searchInput.trim()}"`
                    : activeCategoryMeta.label}
                </Heading>
                <Text variant="supporting" tone="secondary" className="mt-1">
                  {isSearching
                    ? "Searching across all FAQ categories"
                    : activeCategoryMeta.description}
                </Text>
              </div>

              <p
                aria-live="polite"
                className="text-[13px] font-medium text-[var(--ph-color-text-secondary)]"
              >
                {filteredFaqs.length}{" "}
                {filteredFaqs.length === 1 ? "question" : "questions"} shown
              </p>
            </div>

            {accordionItems.length === 0 ? (
              <PublicStateBanner
                status="empty"
                title="No matching questions found"
                message="Try a broader keyword or contact the PsychHub team for assistance."
                action={
                  <div className="flex flex-wrap justify-center gap-3">
                    <Button
                      type="button"
                      variant="outline"
                      size="md"
                      onClick={() => setSearchInput("")}
                    >
                      Reset search
                    </Button>
                    <PublicPillLink
                      href="/contact"
                      variant="navy"
                      rightIcon={<ArrowRight className="h-4 w-4" aria-hidden="true" />}
                    >
                      Contact Us
                    </PublicPillLink>
                  </div>
                }
              />
            ) : (
              <PublicAccordion
                key={isSearching ? `search-${trimmedQuery}` : selectedCategory}
                items={accordionItems}
                mode="single"
                defaultOpenIds={accordionItems[0] ? [accordionItems[0].id] : []}
                iconVariant="plus-minus"
                variant="card"
              />
            )}
          </div>
        </div>
      </PublicSection>

      {/* 3. Bottom Help Banner */}
      <PublicSection surface="pearl" spacing="md">
        <PublicCtaBanner
          variant="gold-tint"
          contained={false}
          title="Need more help?"
          description="Couldn't find the answer you were looking for? Send an enquiry through our contact page."
          artwork={<PublicArtwork variant="leaf-cluster" tone="gold" />}
          actions={
            <PublicPillLink
              href="/contact"
              variant="navy"
              rightIcon={<ArrowRight className="h-4 w-4" aria-hidden="true" />}
            >
              Go to Contact
            </PublicPillLink>
          }
        />
      </PublicSection>
    </PublicPageShell>
  );
}
