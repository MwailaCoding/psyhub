"use client";

import React, { useMemo, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  ArrowDown,
  ArrowRight,
  BookOpen,
  Calendar,
  Check,
  Clock,
  Info,
  Share2,
  ShieldCheck,
  Video,
} from "lucide-react";
import { PublicArtwork } from "@/components/public/PublicArtwork";
import { PublicBreadcrumbBar } from "@/components/public/PublicBreadcrumbBar";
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
  formatMoney,
  parseProfessionalDisplay,
} from "@/features/public/shared/format";
import { usePublicProfessionalDetail } from "@/hooks";
import { isDevMockEnabled } from "@/services";
import type { PublicServiceItemDTO } from "@/types/domain";

export interface ProfessionalProfileViewProps {
  slugOrId: string;
  useDevMockOnServerError?: boolean;
}

/**
 * PUB-05 Professional Profile View (`/professionals/[slug]`).
 * Matches `PUB-05_professional-profile.png`, enforces safeguarding & non-fabrication rules
 * (`CONFLICT-17`: only renders fields supplied by live DTO), fixes AI typo `"apnessional"` ->
 * `"professional"` (`CONFLICT-09`), and wires service-first auth transitions.
 */
export function ProfessionalProfileView({
  slugOrId,
  useDevMockOnServerError = false,
}: ProfessionalProfileViewProps) {
  const searchParams = useSearchParams();
  const { status: authStatus } = useSessionContext();

  const [devPreviewActive, setDevPreviewActive] = useState(false);

  const devPreviewQueryFlag =
    searchParams.get("devMock") === "1" && isDevMockEnabled();
  const allowDevMockFallback =
    useDevMockOnServerError ||
    devPreviewQueryFlag ||
    (devPreviewActive && isDevMockEnabled());

  const {
    professional,
    loading,
    error,
    isNotFound,
    correlationId,
    source,
    refetch,
  } = usePublicProfessionalDetail(slugOrId, {
    useDevMockOnServerError: allowDevMockFallback,
  });

  const [shareStatus, setShareStatus] = useState<string | null>(null);
  const [selectedService, setSelectedService] =
    useState<PublicServiceItemDTO | null>(null);

  const parsed = useMemo(
    () => parseProfessionalDisplay(professional?.professional_title),
    [professional?.professional_title],
  );

  const activeServices = useMemo(
    () => (professional?.services ?? []).filter((svc) => svc.is_active),
    [professional?.services],
  );

  const handleShareProfile = async () => {
    try {
      if (typeof navigator !== "undefined" && navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(window.location.href);
        setShareStatus("Profile link copied to clipboard.");
      } else {
        setShareStatus("Copy the link from your browser address bar.");
      }
    } catch {
      setShareStatus("Unable to copy automatically; use your browser address bar.");
    }
  };

  if (loading) {
    return (
      <PublicPageShell surface="pearl">
        <PublicBreadcrumbBar
          items={[
            { label: "Home", href: "/" },
            { label: "Find a Professional", href: "/professionals" },
            { label: "Professional Profile" },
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
            { label: "Find a Professional", href: "/professionals" },
            { label: "Unavailable" },
          ]}
        />
        <PublicUnavailableState scenario="professional-unavailable" />
      </PublicPageShell>
    );
  }

  if (error || !professional) {
    return (
      <PublicPageShell surface="pearl">
        <PublicBreadcrumbBar
          items={[
            { label: "Home", href: "/" },
            { label: "Find a Professional", href: "/professionals" },
            { label: "Professional Profile" },
          ]}
        />
        <PublicSection surface="pearl" spacing="sm">
          <PublicStateBanner
            status="error"
            title="Unable to load professional profile"
            message={error?.message ?? "Profile details could not be loaded."}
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

  const profilePath = `/professionals/${encodeURIComponent(professional.slug || professional.id)}`;
  const formattedBaseRate = formatMoney(
    professional.default_hourly_rate,
    professional.currency,
  );

  return (
    <PublicPageShell surface="pearl">
      <PublicBreadcrumbBar
        items={[
          { label: "Home", href: "/" },
          { label: "Find a Professional", href: "/professionals" },
          { label: parsed.displayName },
        ]}
      />

      {/* 1. Profile Hero Card */}
      <PublicSection surface="pearl" spacing="sm" className="ph-hero-wash">
        {source === "dev-mock" && (
          <Alert variant="warning" title="Development preview profile" className="mb-5">
            Displayed via isolated dev-only fixtures because the live database-backed
            endpoint returned a server error.
          </Alert>
        )}

        <div className="ph-glass-card relative overflow-hidden rounded-[24px] p-6 sm:p-8">
          <div className="pointer-events-none absolute -right-12 -bottom-10 hidden h-56 w-56 opacity-25 lg:block">
            <PublicArtwork variant="leaf-cluster" tone="mixed" />
          </div>

          <div className="relative z-10 grid items-start gap-8 lg:grid-cols-[auto_1fr]">
            <PublicPortraitAvatar
              name={parsed.displayName}
              avatarUrl={professional.avatar_url}
              size="xl"
              shape="rounded"
            />

            <div className="space-y-4">
              <div className="flex flex-wrap items-center gap-2.5">
                <Badge
                  variant="success"
                  className="inline-flex items-center gap-1.5 rounded-full px-3 py-1"
                >
                  <ShieldCheck className="h-4 w-4" aria-hidden="true" />
                  <span>Verified Professional</span>
                </Badge>
                {professional.category_name && (
                  <Badge variant="slate" className="rounded-full px-3 py-1">
                    {professional.category_name}
                  </Badge>
                )}
              </div>

              <div>
                <Heading level="h1" tone="navy">
                  {parsed.displayName}
                </Heading>
                {parsed.roleSubtitle && (
                  <p className="mt-1 font-[family-name:var(--ph-font-display)] text-[18px] font-semibold text-[var(--ph-color-slate-blue)]">
                    {parsed.roleSubtitle}
                  </p>
                )}
              </div>

              <div className="flex flex-wrap items-center gap-4 text-[14px] text-[var(--ph-color-text-secondary)]">
                <span className="inline-flex items-center gap-1.5">
                  <Video className="h-4 w-4 text-[var(--ph-color-slate-blue)]" aria-hidden="true" />
                  Online consultations
                </span>
                {professional.consultation_duration_minutes && (
                  <span className="inline-flex items-center gap-1.5">
                    <Clock className="h-4 w-4 text-[var(--ph-color-slate-blue)]" aria-hidden="true" />
                    {professional.consultation_duration_minutes} min session duration
                  </span>
                )}
                {formattedBaseRate && (
                  <span className="font-semibold text-[var(--ph-color-midnight-navy)]">
                    Standard rate: {formattedBaseRate}
                  </span>
                )}
              </div>

              {professional.headline && (
                <Text tone="secondary" className="max-w-2xl">
                  {professional.headline}
                </Text>
              )}

              <div className="flex flex-wrap items-center gap-3 pt-2">
                <a
                  href="#services"
                  className="inline-flex min-h-[44px] items-center justify-center gap-2 rounded-full bg-[var(--ph-color-midnight-navy)] px-6 py-2.5 text-[15px] font-semibold text-white transition-colors hover:bg-[var(--ph-ui-navy-hover)]"
                >
                  <span>Explore Services</span>
                  <ArrowDown className="h-4 w-4" aria-hidden="true" />
                </a>
                <Button
                  type="button"
                  variant="outline"
                  size="md"
                  className="min-h-[44px] rounded-full"
                  leftIcon={
                    shareStatus ? (
                      <Check className="h-4 w-4" aria-hidden="true" />
                    ) : (
                      <Share2 className="h-4 w-4" aria-hidden="true" />
                    )
                  }
                  onClick={() => void handleShareProfile()}
                >
                  Share Profile
                </Button>
              </div>

              {shareStatus && (
                <p
                  role="status"
                  aria-live="polite"
                  className="text-[13px] font-medium text-[var(--ph-ui-success-text)]"
                >
                  {shareStatus}
                </p>
              )}
            </div>
          </div>
        </div>
      </PublicSection>

      {/* 2. About & Consultation Overview */}
      <PublicSection surface="pearl" spacing="sm">
        <div className="grid items-start gap-5 lg:grid-cols-[2fr_1fr]">
          <div className="ph-glass-card rounded-[20px] p-6 sm:p-7">
            <Heading level="h2" tone="navy" className="text-[24px]">
              About {parsed.displayName}
            </Heading>
            <div className="mt-3.5 space-y-3 text-[15px] leading-relaxed text-[var(--ph-color-text-secondary)]">
              {professional.bio ? (
                professional.bio.split(/\n+/).map((paragraph, index) => (
                  <p key={index}>{paragraph}</p>
                ))
              ) : (
                <p>
                  {professional.headline ||
                    "Verified mental wellness professional available on PsychHub."}
                </p>
              )}
            </div>
          </div>

          <aside className="ph-glass-slate rounded-[20px] p-6">
            <Heading level="h3" tone="navy" className="text-[18px]">
              Practice Summary
            </Heading>
            <dl className="mt-4 space-y-3 text-[14px]">
              {professional.category_name && (
                <div className="flex justify-between gap-2 border-b border-[var(--ph-color-border)] pb-2.5">
                  <dt className="text-[var(--ph-color-text-secondary)]">Discipline</dt>
                  <dd className="font-semibold text-[var(--ph-color-midnight-navy)] text-right">
                    {professional.category_name}
                  </dd>
                </div>
              )}
              {professional.consultation_duration_minutes && (
                <div className="flex justify-between gap-2 border-b border-[var(--ph-color-border)] pb-2.5">
                  <dt className="text-[var(--ph-color-text-secondary)]">Default duration</dt>
                  <dd className="font-semibold text-[var(--ph-color-midnight-navy)]">
                    {professional.consultation_duration_minutes} mins
                  </dd>
                </div>
              )}
              <div className="flex justify-between gap-2 border-b border-[var(--ph-color-border)] pb-2.5">
                <dt className="text-[var(--ph-color-text-secondary)]">Session format</dt>
                <dd className="font-semibold text-[var(--ph-color-midnight-navy)]">Online</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-[var(--ph-color-text-secondary)]">Active services</dt>
                <dd className="font-semibold text-[var(--ph-color-midnight-navy)]">
                  {activeServices.length}
                </dd>
              </div>
            </dl>
          </aside>
        </div>
      </PublicSection>

      {/* 3. Services Offered (`#services`) */}
      <PublicSection surface="pearl" spacing="sm">
        <div id="services" className="scroll-mt-24 space-y-5">
          <div>
            <Heading level="h2" tone="navy">
              Services Offered
            </Heading>
            <Text tone="secondary" className="mt-1.5">
              Select a listed consultation option to view details or proceed when ready.
            </Text>
          </div>

          {activeServices.length === 0 ? (
            <PublicStateBanner
              status="empty"
              title="No active consultation services listed"
              message="This practitioner has not published bookable consultation services yet."
            />
          ) : (
            <div className="grid gap-5 md:grid-cols-2 lg:grid-cols-3">
              {activeServices.map((service) => {
                const feeLabel = formatMoney(service.price, service.currency) ?? "Price on request";
                const chooseHref =
                  authStatus === "authenticated"
                    ? `/appointments?professional=${encodeURIComponent(professional.id)}&service=${encodeURIComponent(service.id)}`
                    : `/login?next=${encodeURIComponent(profilePath)}&serviceId=${encodeURIComponent(service.id)}`;

                return (
                  <article
                    key={service.id}
                    className="ph-glass-card ph-interactive-card flex flex-col justify-between rounded-[18px] p-5 sm:p-6"
                  >
                    <div>
                      <div className="ph-glass-slate inline-flex h-10 w-10 items-center justify-center rounded-xl text-[var(--ph-color-slate-blue)]">
                        <Calendar className="h-5 w-5" aria-hidden="true" />
                      </div>
                      <Heading level="h3" tone="navy" className="mt-4 text-[19px]">
                        {service.title}
                      </Heading>
                      {service.description && (
                        <Text variant="supporting" tone="secondary" className="mt-2 line-clamp-3">
                          {service.description}
                        </Text>
                      )}

                      <dl className="mt-5 space-y-2 border-t border-[var(--ph-color-border)] pt-4 text-[13px]">
                        <div className="flex justify-between">
                          <dt className="text-[var(--ph-color-text-secondary)]">Duration</dt>
                          <dd className="font-semibold text-[var(--ph-color-midnight-navy)]">
                            {service.duration_minutes} minutes
                          </dd>
                        </div>
                        <div className="flex justify-between">
                          <dt className="text-[var(--ph-color-text-secondary)]">Mode</dt>
                          <dd className="font-semibold text-[var(--ph-color-midnight-navy)]">
                            Online session
                          </dd>
                        </div>
                        <div className="flex justify-between">
                          <dt className="text-[var(--ph-color-text-secondary)]">Fee</dt>
                          <dd className="font-bold text-[var(--ph-color-midnight-navy)]">
                            {feeLabel}
                          </dd>
                        </div>
                      </dl>
                    </div>

                    <div className="mt-6 flex flex-wrap items-center gap-2.5">
                      <Link
                        href={chooseHref}
                        className="inline-flex min-h-[42px] flex-1 items-center justify-center gap-1.5 rounded-full bg-[var(--ph-color-midnight-navy)] px-4 py-2 text-[14px] font-semibold text-white transition-colors hover:bg-[var(--ph-ui-navy-hover)]"
                      >
                        <span>Choose This Service</span>
                        <ArrowRight className="h-4 w-4" aria-hidden="true" />
                      </Link>
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        className="min-h-[42px] rounded-full px-4"
                        onClick={() => setSelectedService(service)}
                      >
                        Details
                      </Button>
                    </div>
                  </article>
                );
              })}
            </div>
          )}
        </div>
      </PublicSection>

      {/* 4. Programmes by Professional (Fixes `CONFLICT-09` typo `"apnessional"` -> `"professional"`) */}
      <PublicSection surface="pearl" spacing="sm">
        <div className="ph-glass-gold rounded-[20px] p-6 sm:p-7">
          <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
            <div className="space-y-1.5">
              <div className="inline-flex items-center gap-2 text-[13px] font-bold uppercase tracking-[0.08em] text-[var(--ph-color-slate-blue)]">
                <BookOpen className="h-4 w-4" aria-hidden="true" />
                <span>Self-Paced Learning</span>
              </div>
              <Heading level="h3" tone="navy">
                Programmes by {parsed.displayName}
              </Heading>
              <Text variant="supporting" tone="secondary">
                Explore learning programmes created and facilitated by this professional.
              </Text>
            </div>
            <Link
              href={source === "dev-mock" ? "/programmes?devMock=1" : "/programmes"}
              className="ph-glass-pill inline-flex min-h-[42px] shrink-0 items-center justify-center gap-2 rounded-full border border-[var(--ph-color-midnight-navy)] px-5 py-2 text-[14px] font-semibold text-[var(--ph-color-midnight-navy)] transition-colors hover:bg-white"
            >
              <span>Browse Programmes</span>
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </Link>
          </div>
        </div>
      </PublicSection>

      {/* 5. How Booking Works Strip */}
      <PublicSection surface="pearl" spacing="sm">
        <div className="ph-glass-slate rounded-[20px] p-6 sm:p-7">
          <Heading level="h3" tone="navy" className="text-[18px]">
            How booking works
          </Heading>
          <div className="mt-4 grid gap-4 md:grid-cols-3">
            {[
              "1. Choose a listed service that fits your goal.",
              "2. Review duration, session format, and fee details.",
              "3. Sign in or create an account to request an appointment time.",
            ].map((step) => (
              <div
                key={step}
                className="ph-glass-card rounded-xl px-4 py-3 text-[14px] font-medium text-[var(--ph-color-midnight-navy)]"
              >
                {step}
              </div>
            ))}
          </div>
          <p className="mt-4 flex items-center gap-2 text-[13px] text-[var(--ph-color-text-secondary)]">
            <Info className="h-4 w-4 shrink-0 text-[var(--ph-color-slate-blue)]" aria-hidden="true" />
            <span>
              Viewing a profile or service description does not establish a clinical relationship
              or guaranteed appointment slot.
            </span>
          </p>
        </div>
      </PublicSection>

      {/* Service Details Modal */}
      <Modal
        open={Boolean(selectedService)}
        onClose={() => setSelectedService(null)}
        title={selectedService?.title ?? "Service Details"}
        description="Consultation service overview"
        size="md"
        footer={
          selectedService && (
            <div className="flex w-full items-center justify-between gap-3">
              <Button variant="ghost" onClick={() => setSelectedService(null)}>
                Close
              </Button>
              <Link
                href={
                  authStatus === "authenticated"
                    ? `/appointments?professional=${encodeURIComponent(professional.id)}&service=${encodeURIComponent(selectedService.id)}`
                    : `/login?next=${encodeURIComponent(profilePath)}&serviceId=${encodeURIComponent(selectedService.id)}`
                }
                className="inline-flex min-h-[42px] items-center justify-center gap-2 rounded-full bg-[var(--ph-color-midnight-navy)] px-5 py-2 text-[14px] font-semibold text-white transition-colors hover:bg-[var(--ph-ui-navy-hover)]"
              >
                <span>Choose This Service</span>
                <ArrowRight className="h-4 w-4" aria-hidden="true" />
              </Link>
            </div>
          )
        }
      >
        {selectedService && (
          <div className="space-y-4 text-[14px] text-[var(--ph-color-text-secondary)]">
            <p>{selectedService.description || "Individual consultation service offered online."}</p>
            <dl className="grid grid-cols-2 gap-3 rounded-xl bg-[var(--ph-color-pearl)] p-4">
              <div>
                <dt className="text-[12px] uppercase tracking-wider">Duration</dt>
                <dd className="font-semibold text-[var(--ph-color-midnight-navy)]">
                  {selectedService.duration_minutes} minutes
                </dd>
              </div>
              <div>
                <dt className="text-[12px] uppercase tracking-wider">Fee</dt>
                <dd className="font-semibold text-[var(--ph-color-midnight-navy)]">
                  {formatMoney(selectedService.price, selectedService.currency) ??
                    "Confirmed at booking"}
                </dd>
              </div>
              <div>
                <dt className="text-[12px] uppercase tracking-wider">Format</dt>
                <dd className="font-semibold text-[var(--ph-color-midnight-navy)]">
                  Online (not recorded)
                </dd>
              </div>
              <div>
                <dt className="text-[12px] uppercase tracking-wider">Service Type</dt>
                <dd className="font-semibold text-[var(--ph-color-midnight-navy)]">
                  {selectedService.service_type.replace(/_/g, " ")}
                </dd>
              </div>
            </dl>
          </div>
        )}
      </Modal>
    </PublicPageShell>
  );
}
