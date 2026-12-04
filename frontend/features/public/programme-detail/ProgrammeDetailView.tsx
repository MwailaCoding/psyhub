"use client";

import React, { useMemo, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import {
  ArrowRight,
  BookOpen,
  Clock,
  Eye,
  GraduationCap,
  Layers,
  Lock,
  PlayCircle,
  ShieldCheck,
} from "lucide-react";
import { PublicAccordion, type PublicAccordionItem } from "@/components/public/PublicAccordion";
import { PublicArtwork } from "@/components/public/PublicArtwork";
import { PublicBreadcrumbBar } from "@/components/public/PublicBreadcrumbBar";
import { PublicCtaBanner } from "@/components/public/PublicCtaBanner";
import { PublicPageShell } from "@/components/public/PublicPageShell";
import { PublicPortraitAvatar } from "@/components/public/PublicPortraitAvatar";
import { PublicSection } from "@/components/public/PublicSection";
import {
  PublicListSkeleton,
  PublicStateBanner,
} from "@/components/public/PublicStateBanner";
import { PublicUnavailableState } from "@/components/public/PublicUnavailableState";
import { Alert } from "@/components/ui/Alert";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Modal } from "@/components/ui/Modal";
import { Heading, Text } from "@/components/ui/Typography";
import { useSessionContext } from "@/features/auth/SessionProvider";
import {
  formatDurationSeconds,
  formatMoney,
  formatProgrammeDifficulty,
  parseProfessionalDisplay,
} from "@/features/public/shared/format";
import { usePublicProgrammeDetail } from "@/hooks";
import { ApiClientError } from "@/lib/api";
import { isDevMockEnabled, programmesService } from "@/services";
import type { LessonPreviewDTO } from "@/types/domain";

export interface ProgrammeDetailViewProps {
  slug: string;
  useDevMockOnServerError?: boolean;
}

/**
 * PUB-07 Programme Detail View (`/programmes/[slug]`).
 * Matches `PUB-07_programme-detail.png`, uses `creator.profile_id` (`CONFLICT-17`),
 * fixes AI typo `"individualsls"` -> `"individuals"` (`CONFLICT-09`), guards lesson preview
 * behind `is_preview === true`, never grants entitlement on checkout init, and omits
 * unsupported certificates/quizzes/outcomes (`CONFLICT-17`).
 */
export function ProgrammeDetailView({
  slug,
  useDevMockOnServerError = false,
}: ProgrammeDetailViewProps) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { status: authStatus } = useSessionContext();

  const [devPreviewActive, setDevPreviewActive] = useState(false);
  const [activeTab, setActiveTab] = useState<"overview" | "curriculum" | "creator">(
    "overview",
  );

  const devPreviewQueryFlag =
    searchParams.get("devMock") === "1" && isDevMockEnabled();
  const allowDevMockFallback =
    useDevMockOnServerError ||
    devPreviewQueryFlag ||
    (devPreviewActive && isDevMockEnabled());

  const {
    programme,
    access,
    loading,
    error,
    isNotFound,
    correlationId,
    source,
    refetch,
    fetchLessonPreview,
  } = usePublicProgrammeDetail(slug, {
    useDevMockOnServerError: allowDevMockFallback,
  });

  const [enrolPending, setEnrolPending] = useState(false);
  const [enrolFeedback, setEnrolFeedback] = useState<{
    variant: "success" | "info" | "error";
    message: string;
  } | null>(null);

  const [previewLesson, setPreviewLesson] = useState<LessonPreviewDTO | null>(null);
  const [previewTitle, setPreviewTitle] = useState<string>("");
  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const [previewOpen, setPreviewOpen] = useState(false);

  const sortedModules = useMemo(() => {
    if (!programme) return [];
    return [...programme.modules].sort((a, b) => a.display_order - b.display_order);
  }, [programme]);

  const totalLessons = useMemo(
    () => sortedModules.reduce((acc, mod) => acc + mod.lessons.length, 0),
    [sortedModules],
  );

  const creatorDisplay = useMemo(
    () => parseProfessionalDisplay(programme?.creator?.professional_title),
    [programme?.creator?.professional_title],
  );

  const handleOpenPreview = async (lessonSlug: string, lessonTitle: string) => {
    setPreviewTitle(lessonTitle);
    setPreviewLesson(null);
    setPreviewError(null);
    setPreviewLoading(true);
    setPreviewOpen(true);

    try {
      const data = await fetchLessonPreview(lessonSlug);
      setPreviewLesson(data);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setPreviewError(err.message);
      } else {
        setPreviewError("Lesson preview is currently unavailable.");
      }
    } finally {
      setPreviewLoading(false);
    }
  };

  const handleEnrolAction = async () => {
    if (!programme) return;

    if (access?.has_access) {
      router.push(`/my-learning/${encodeURIComponent(programme.slug)}`);
      return;
    }

    if (authStatus !== "authenticated") {
      router.push(
        `/login?next=${encodeURIComponent(`/programmes/${programme.slug}`)}&action=enrol`,
      );
      return;
    }

    setEnrolPending(true);
    setEnrolFeedback(null);

    try {
      if (programme.pricing_type === "free") {
        const res = await programmesService.enrollFree(programme.slug);
        setEnrolFeedback({
          variant: "success",
          message:
            res.data.message ||
            "Enrolment confirmed. You can now access this programme in My Learning.",
        });
        await refetch();
      } else {
        const res = await programmesService.createCheckout(programme.slug, {
          return_url:
            typeof window !== "undefined" ? window.location.href : undefined,
        });
        setEnrolFeedback({
          variant: "info",
          message:
            res.data.message ||
            "Payment obligation initiated. Access is activated automatically after payment verification completes.",
        });
      }
    } catch (err) {
      if (err instanceof ApiClientError) {
        if (err.isAuthError) {
          router.push(
            `/login?next=${encodeURIComponent(`/programmes/${programme.slug}`)}&action=enrol`,
          );
          return;
        }
        setEnrolFeedback({
          variant: "error",
          message: `${err.message} (Ref: ${err.correlationId})`,
        });
      } else {
        setEnrolFeedback({
          variant: "error",
          message: "Unable to process your enrolment request right now.",
        });
      }
    } finally {
      setEnrolPending(false);
    }
  };

  const accordionItems = useMemo<PublicAccordionItem[]>(() => {
    return sortedModules.map((mod, idx) => {
      const moduleNum = String(idx + 1).padStart(2, "0");
      const sortedLessons = [...mod.lessons].sort(
        (a, b) => a.display_order - b.display_order,
      );

      return {
        id: mod.id,
        title: `${moduleNum}. ${mod.title}`,
        content: (
          <div className="space-y-4">
            {mod.description && (
              <p className="text-[14px] text-[var(--ph-color-text-secondary)]">
                {mod.description}
              </p>
            )}
            <ul className="divide-y divide-[var(--ph-color-border)] rounded-xl border border-[var(--ph-color-border)] bg-[var(--ph-color-pearl)]/55">
              {sortedLessons.map((lesson, lessonIdx) => {
                const durationLabel = formatDurationSeconds(lesson.duration_seconds);
                return (
                  <li
                    key={lesson.id}
                    className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 text-[14px]"
                  >
                    <div className="flex items-center gap-3">
                      <span className="text-[var(--ph-color-slate-blue)]">
                        {lesson.is_preview ? (
                          <PlayCircle className="h-4 w-4" aria-hidden="true" />
                        ) : (
                          <Lock className="h-4 w-4 text-[var(--ph-color-text-secondary)]" aria-hidden="true" />
                        )}
                      </span>
                      <div>
                        <p className="font-medium text-[var(--ph-color-midnight-navy)]">
                          Lesson {lessonIdx + 1}: {lesson.title}
                        </p>
                        <p className="text-[12px] text-[var(--ph-color-text-secondary)]">
                          {lesson.content_type}
                          {durationLabel ? ` • ${durationLabel}` : ""}
                        </p>
                      </div>
                    </div>

                    {lesson.is_preview ? (
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        leftIcon={<Eye className="h-3.5 w-3.5" aria-hidden="true" />}
                        onClick={() =>
                          void handleOpenPreview(lesson.slug, lesson.title)
                        }
                      >
                        Preview Lesson
                      </Button>
                    ) : (
                      <span className="text-[12px] font-medium text-[var(--ph-color-text-secondary)]">
                        Included after enrolment
                      </span>
                    )}
                  </li>
                );
              })}
            </ul>
          </div>
        ),
      };
    });
  }, [sortedModules]);

  if (loading) {
    return (
      <PublicPageShell surface="pearl">
        <PublicBreadcrumbBar
          items={[
            { label: "Home", href: "/" },
            { label: "Programmes", href: "/programmes" },
            { label: "Programme Detail" },
          ]}
        />
        <PublicSection surface="pearl" spacing="md">
          <PublicListSkeleton layout="list" count={3} />
        </PublicSection>
      </PublicPageShell>
    );
  }

  if (isNotFound) {
    return (
      <PublicPageShell surface="pearl">
        <PublicBreadcrumbBar
          items={[
            { label: "Home", href: "/" },
            { label: "Programmes", href: "/programmes" },
            { label: "Unavailable" },
          ]}
        />
        <PublicUnavailableState scenario="programme-unavailable" />
      </PublicPageShell>
    );
  }

  if (error || !programme) {
    return (
      <PublicPageShell surface="pearl">
        <PublicBreadcrumbBar
          items={[
            { label: "Home", href: "/" },
            { label: "Programmes", href: "/programmes" },
            { label: "Programme Detail" },
          ]}
        />
        <PublicSection surface="pearl" spacing="sm">
          <PublicStateBanner
            status="error"
            title="Unable to load programme"
            message={error?.message ?? "Programme details could not be loaded."}
            errorCode={error?.errorCode}
            correlationId={correlationId ?? undefined}
            onRetry={() => void refetch()}
            retryLabel="Retry"
            action={
              error?.isServerError && isDevMockEnabled() ? (
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  onClick={() => setDevPreviewActive(true)}
                >
                  Preview Sample Data (Dev Only)
                </Button>
              ) : undefined
            }
          />
        </PublicSection>
      </PublicPageShell>
    );
  }

  const priceDisplay =
    programme.pricing_type === "free"
      ? "Free"
      : formatMoney(programme.price, programme.currency) ?? "Paid";
  const ctaLabel = access?.has_access ? "Continue Learning" : "Enrol in Programme";

  return (
    <PublicPageShell surface="pearl">
      <PublicBreadcrumbBar
        items={[
          { label: "Home", href: "/" },
          { label: "Programmes", href: "/programmes" },
          { label: programme.title },
        ]}
      />

      {/* 1. Detail Hero Grid + Sticky Dark Navy Enrolment Card */}
      <PublicSection surface="pearl" spacing="sm" className="ph-hero-wash">
        {source === "dev-mock" && (
          <Alert variant="warning" title="Development preview programme" className="mb-5">
            Displayed via isolated dev-only fixtures because the live database-backed
            endpoint returned a server error.
          </Alert>
        )}

        <div className="grid items-start gap-6 lg:grid-cols-[1.65fr_1fr]">
          {/* Left Hero Summary */}
          <div className="ph-glass-card rounded-[24px] p-6 sm:p-7">
            <div className="grid items-start gap-6 sm:grid-cols-[190px_1fr]">
              <div className="aspect-square w-full max-w-[200px] overflow-hidden rounded-[18px] border border-[var(--ph-color-border)] bg-[var(--ph-color-pearl)]">
                <PublicArtwork
                  variant="programme-cover"
                  coverSeed={programme.slug}
                  alt={`${programme.title} cover artwork`}
                />
              </div>

              <div className="space-y-3.5">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge variant="slate" className="rounded-full">
                    {formatProgrammeDifficulty(programme.difficulty_level)}
                  </Badge>
                  <Badge variant="navy" className="rounded-full">
                    Self-paced
                  </Badge>
                </div>

                <Heading level="h1" tone="navy" className="text-[28px] sm:text-[34px]">
                  {programme.title}
                </Heading>

                {programme.summary && (
                  <Text tone="secondary">{programme.summary}</Text>
                )}

                <div className="flex flex-wrap items-center gap-3 pt-1 text-[14px]">
                  <span className="inline-flex items-center gap-1.5 font-semibold text-[var(--ph-color-midnight-navy)]">
                    <ShieldCheck
                      className="h-4 w-4 text-[var(--ph-ui-success-text)]"
                      aria-hidden="true"
                    />
                    Created by {creatorDisplay.displayName}
                  </span>
                  <span className="text-[var(--ph-color-text-secondary)]">
                    • {sortedModules.length} modules • {totalLessons} lessons
                  </span>
                </div>
              </div>
            </div>

            {/* Jump Pills */}
            <nav
              aria-label="Programme sections"
              className="mt-5 flex flex-wrap gap-2 border-t border-[var(--ph-color-border)] pt-4"
            >
              {(
                [
                  { id: "overview", href: "#overview", label: "Overview" },
                  { id: "curriculum", href: "#curriculum", label: "Curriculum" },
                  { id: "creator", href: "#creator", label: "About the Creator" },
                ] as const
              ).map((tab) => {
                const isActive = activeTab === tab.id;
                return (
                  <a
                    key={tab.href}
                    href={tab.href}
                    aria-current={isActive ? "true" : undefined}
                    onClick={() => setActiveTab(tab.id)}
                    className={
                      isActive
                        ? "rounded-full bg-[var(--ph-color-midnight-navy)] px-4 py-2 text-[13px] font-semibold text-white transition-colors"
                        : "ph-glass-pill rounded-full px-4 py-2 text-[13px] font-semibold text-[var(--ph-color-midnight-navy)] transition-colors hover:border-[var(--ph-color-slate-blue)]"
                    }
                  >
                    {tab.label}
                  </a>
                );
              })}
            </nav>
          </div>

          {/* Right Sticky Dark Navy Enrolment Card */}
          <aside className="relative overflow-hidden rounded-[24px] bg-[var(--ph-color-midnight-navy)] p-7 text-white shadow-lg lg:sticky lg:top-24">
            <div className="pointer-events-none absolute -right-8 -bottom-8 h-44 w-44 opacity-20">
              <PublicArtwork variant="leaf-cluster" tone="gold" />
            </div>

            <div className="relative z-10 space-y-5">
              <p className="text-[12px] font-bold uppercase tracking-[0.12em] text-[var(--ph-color-soft-gold)]">
                ENROL IN THIS PROGRAMME
              </p>

              <div>
                <Heading level="h2" tone="inverse" className="text-[24px]">
                  {access?.has_access ? "You have access" : "Ready to begin?"}
                </Heading>
                <p className="mt-1.5 text-[14px] text-[var(--ph-color-cool-grey)]">
                  Self-paced modules designed for flexible everyday learning.
                </p>
              </div>

              <div className="border-y border-white/15 py-4">
                <p className="text-[12px] uppercase tracking-wider text-[var(--ph-color-cool-grey)]">
                  Programme fee
                </p>
                <p className="mt-1 font-[family-name:var(--ph-font-display)] text-[30px] font-extrabold text-[var(--ph-color-soft-gold)]">
                  {priceDisplay}
                </p>
              </div>

              <Button
                type="button"
                variant="primary"
                size="lg"
                loading={enrolPending}
                onClick={() => void handleEnrolAction()}
                rightIcon={<ArrowRight className="h-4 w-4" aria-hidden="true" />}
                className="w-full rounded-full bg-[var(--ph-color-soft-gold)] text-[var(--ph-color-midnight-navy)] hover:bg-[var(--ph-ui-gold-hover)]"
              >
                {ctaLabel}
              </Button>

              {enrolFeedback && (
                <Alert variant={enrolFeedback.variant} className="text-[13px]">
                  {enrolFeedback.message}
                </Alert>
              )}

              <p className="flex items-start gap-2 text-[12px] text-[var(--ph-color-cool-grey)]">
                <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-[var(--ph-color-soft-gold)]" aria-hidden="true" />
                <span>
                  Access is activated after enrolment and (where applicable) verified payment.
                </span>
              </p>
            </div>
          </aside>
        </div>
      </PublicSection>

      {/* 2. Body 2-Column Content */}
      <PublicSection surface="pearl" spacing="sm">
        <div className="grid items-start gap-6 lg:grid-cols-[1.65fr_1fr]">
          {/* Left Column: Overview & Curriculum */}
          <div className="space-y-6">
            <section
              id="overview"
              className="ph-glass-card scroll-mt-24 rounded-[20px] p-6 sm:p-7"
            >
              <Heading level="h2" tone="navy" className="text-[24px]">
                Programme overview
              </Heading>
              <Text tone="secondary" className="mt-4 leading-relaxed">
                {programme.description ||
                  programme.summary ||
                  "Structured self-paced educational programme on PsychHub."}
              </Text>

              <div className="mt-6 grid gap-4 border-t border-[var(--ph-color-border)] pt-6 sm:grid-cols-3">
                <div>
                  <p className="text-[12px] font-semibold uppercase tracking-wider text-[var(--ph-color-text-secondary)]">
                    Level
                  </p>
                  <p className="mt-1 font-semibold text-[var(--ph-color-midnight-navy)]">
                    {formatProgrammeDifficulty(programme.difficulty_level)}
                  </p>
                </div>
                <div>
                  <p className="text-[12px] font-semibold uppercase tracking-wider text-[var(--ph-color-text-secondary)]">
                    Structure
                  </p>
                  <p className="mt-1 font-semibold text-[var(--ph-color-midnight-navy)]">
                    {sortedModules.length} modules • {totalLessons} lessons
                  </p>
                </div>
                <div>
                  <p className="text-[12px] font-semibold uppercase tracking-wider text-[var(--ph-color-text-secondary)]">
                    Access
                  </p>
                  <p className="mt-1 font-semibold text-[var(--ph-color-midnight-navy)]">
                    Lifetime access after enrolment
                  </p>
                </div>
              </div>
            </section>

            <section id="curriculum" className="scroll-mt-24 space-y-4">
              <div>
                <Heading level="h2" tone="navy" className="text-[24px]">
                  Programme curriculum
                </Heading>
                <Text variant="supporting" tone="secondary" className="mt-1">
                  Explore modules and preview selected sample lessons before enrolling.
                </Text>
              </div>

              {accordionItems.length === 0 ? (
                <PublicStateBanner
                  status="empty"
                  title="Curriculum outline coming soon"
                  message="Module details for this programme have not been published yet."
                />
              ) : (
                <PublicAccordion
                  items={accordionItems}
                  mode="multiple"
                  defaultOpenIds={accordionItems[0] ? [accordionItems[0].id] : []}
                  showExpandAll
                  iconVariant="chevron"
                />
              )}
            </section>
          </div>

          {/* Right Column: Creator & At a Glance */}
          <div className="space-y-5">
            {/* Creator Card (Uses `creator.profile_id` and fixes typo `"individualsls"` -> `"individuals"`) */}
            <section
              id="creator"
              className="ph-glass-card scroll-mt-24 rounded-[20px] p-6"
            >
              <Heading level="h3" tone="navy" className="text-[18px]">
                Programme Creator
              </Heading>

              <div className="mt-4 flex items-center gap-4">
                <PublicPortraitAvatar name={creatorDisplay.displayName} size="md" />
                <div className="min-w-0">
                  <p className="font-[family-name:var(--ph-font-display)] text-[16px] font-bold text-[var(--ph-color-midnight-navy)]">
                    {creatorDisplay.displayName}
                  </p>
                  {creatorDisplay.roleSubtitle && (
                    <p className="text-[13px] text-[var(--ph-color-slate-blue)]">
                      {creatorDisplay.roleSubtitle}
                    </p>
                  )}
                </div>
              </div>

              <Text variant="supporting" tone="secondary" className="mt-4">
                {programme.creator?.headline ||
                  "A verified practitioner dedicated to supporting individuals through structured mental wellness learning."}
              </Text>

              {programme.creator?.profile_id && (
                <div className="mt-5">
                  <Link
                    href={
                      source === "dev-mock"
                        ? `/professionals/${encodeURIComponent(programme.creator.profile_id)}?devMock=1`
                        : `/professionals/${encodeURIComponent(programme.creator.profile_id)}`
                    }
                    className="inline-flex items-center gap-1.5 text-[14px] font-semibold text-[var(--ph-color-slate-blue)] hover:text-[var(--ph-color-midnight-navy)] hover:underline underline-offset-4"
                  >
                    <span>View Professional Profile</span>
                    <ArrowRight className="h-4 w-4" aria-hidden="true" />
                  </Link>
                </div>
              )}
            </section>

            {/* At a glance */}
            <aside className="ph-glass-slate rounded-[20px] p-6">
              <Heading level="h3" tone="navy" className="text-[18px]">
                Programme at a glance
              </Heading>
              <dl className="mt-4 space-y-3 text-[14px]">
                <div className="flex items-center justify-between gap-2 border-b border-[var(--ph-color-border)] pb-2.5">
                  <dt className="inline-flex items-center gap-2 text-[var(--ph-color-text-secondary)]">
                    <GraduationCap className="h-4 w-4" aria-hidden="true" />
                    Difficulty
                  </dt>
                  <dd className="font-semibold text-[var(--ph-color-midnight-navy)]">
                    {formatProgrammeDifficulty(programme.difficulty_level)}
                  </dd>
                </div>
                <div className="flex items-center justify-between gap-2 border-b border-[var(--ph-color-border)] pb-2.5">
                  <dt className="inline-flex items-center gap-2 text-[var(--ph-color-text-secondary)]">
                    <Layers className="h-4 w-4" aria-hidden="true" />
                    Modules
                  </dt>
                  <dd className="font-semibold text-[var(--ph-color-midnight-navy)]">
                    {sortedModules.length}
                  </dd>
                </div>
                <div className="flex items-center justify-between gap-2 border-b border-[var(--ph-color-border)] pb-2.5">
                  <dt className="inline-flex items-center gap-2 text-[var(--ph-color-text-secondary)]">
                    <BookOpen className="h-4 w-4" aria-hidden="true" />
                    Lessons
                  </dt>
                  <dd className="font-semibold text-[var(--ph-color-midnight-navy)]">
                    {totalLessons}
                  </dd>
                </div>
                <div className="flex items-center justify-between gap-2 border-b border-[var(--ph-color-border)] pb-2.5">
                  <dt className="inline-flex items-center gap-2 text-[var(--ph-color-text-secondary)]">
                    <Clock className="h-4 w-4" aria-hidden="true" />
                    Format
                  </dt>
                  <dd className="font-semibold text-[var(--ph-color-midnight-navy)]">
                    Self-paced
                  </dd>
                </div>
                <div className="flex items-center justify-between gap-2">
                  <dt className="text-[var(--ph-color-text-secondary)]">Access</dt>
                  <dd className="font-semibold text-[var(--ph-color-midnight-navy)]">
                    Lifetime after enrolment
                  </dd>
                </div>
              </dl>
            </aside>
          </div>
        </div>
      </PublicSection>

      {/* 3. Bottom Access Banner */}
      <PublicSection surface="pearl" spacing="md">
        <PublicCtaBanner
          variant="slate-tint"
          contained={false}
          title="Access to the programme"
          description="This is a self-paced programme. After successful enrolment (and payment, where applicable), you'll find it in My Learning."
          artwork={<PublicArtwork variant="leaf-cluster" tone="slate" />}
          actions={
            <Button
              type="button"
              variant="primary"
              size="lg"
              loading={enrolPending}
              onClick={() => void handleEnrolAction()}
              rightIcon={<ArrowRight className="h-4 w-4" aria-hidden="true" />}
              className="rounded-full bg-[var(--ph-color-soft-gold)] text-[var(--ph-color-midnight-navy)] hover:bg-[var(--ph-ui-gold-hover)]"
            >
              {ctaLabel}
            </Button>
          }
        />
      </PublicSection>

      {/* Lesson Preview Modal */}
      <Modal
        open={previewOpen}
        onClose={() => setPreviewOpen(false)}
        title={previewLesson?.title || previewTitle || "Lesson Preview"}
        description="Free sample lesson preview"
        size="lg"
        footer={
          <Button variant="outline" onClick={() => setPreviewOpen(false)}>
            Close Preview
          </Button>
        }
      >
        {previewLoading && <p className="text-[14px]">Loading preview...</p>}
        {previewError && <Alert variant="error">{previewError}</Alert>}
        {!previewLoading && !previewError && previewLesson && (
          <div className="space-y-4 text-[14px] leading-relaxed text-[var(--ph-color-text-secondary)]">
            <p className="text-[12px] font-semibold uppercase tracking-wider text-[var(--ph-color-slate-blue)]">
              Content type: {previewLesson.content_type}
            </p>
            <p className="whitespace-pre-line text-[var(--ph-color-text-primary)]">
              {previewLesson.body_content ||
                "Preview metadata loaded. Enrol in the programme for complete access."}
            </p>
            {previewLesson.media_stream_url && (
              <p className="text-[13px] text-[var(--ph-color-slate-blue)]">
                Preview media stream available for this sample lesson.
              </p>
            )}
          </div>
        )}
      </Modal>
    </PublicPageShell>
  );
}
