"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import {
  ArrowRight,
  BookOpen,
  Clock,
  GraduationCap,
  Layers,
  Tag,
} from "lucide-react";
import { PublicArtwork } from "@/components/public/PublicArtwork";
import { PublicCtaBanner, PublicPillLink } from "@/components/public/PublicCtaBanner";
import { PublicAccentPhrase, PublicHero } from "@/components/public/PublicHero";
import { PublicPageShell } from "@/components/public/PublicPageShell";
import { PublicSection } from "@/components/public/PublicSection";
import { PublicSearchBar } from "@/components/public/PublicSearchBar";
import {
  PublicFilterSidebar,
  type PublicFilterGroup,
} from "@/components/public/PublicFilterSidebar";
import { PublicMobileFilterDrawer } from "@/components/public/PublicMobileFilterDrawer";
import {
  PublicListSkeleton,
  PublicStateBanner,
} from "@/components/public/PublicStateBanner";
import { Alert } from "@/components/ui/Alert";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Pagination } from "@/components/ui/Pagination";
import { Heading, Text } from "@/components/ui/Typography";
import {
  formatMoney,
  formatProgrammeDifficulty,
  parseProfessionalDisplay,
} from "@/features/public/shared/format";
import { usePublicProgrammes } from "@/hooks";
import { isDevMockEnabled, type PublicProgrammesQuery } from "@/services";
import type { PublicProgrammeSummaryDTO } from "@/types/domain";

const PRICING_OPTIONS = [
  { value: "", label: "All Programmes" },
  { value: "free", label: "Free Programmes" },
  { value: "paid", label: "Paid Programmes" },
];

const DIFFICULTY_OPTIONS = [
  { value: "", label: "All Levels" },
  { value: "beginner", label: "Beginner" },
  { value: "intermediate", label: "Intermediate" },
  { value: "advanced", label: "Advanced" },
  { value: "all_levels", label: "Open to All" },
];

export interface ProgrammesCatalogViewProps {
  useDevMockOnServerError?: boolean;
}

/**
 * PUB-06 Programmes Listing View (`/programmes`).
 * Faithfully reproduces `PUB-06_programmes-listing.png` using bespoke brand-palette
 * SVG programme covers (`CONFLICT-04`), honest backend filter capabilities (`CONFLICT-16`),
 * explicit error/empty/loading states (`CONFLICT-17`), and no fabricated ratings/reviews.
 */
export function ProgrammesCatalogView({
  useDevMockOnServerError = false,
}: ProgrammesCatalogViewProps) {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();

  const initialQueryFromUrl = useMemo<PublicProgrammesQuery>(() => {
    const q = searchParams.get("q") ?? searchParams.get("query") ?? "";
    const pricing = searchParams.get("pricing_type") ?? "";
    const difficulty = searchParams.get("difficulty_level") ?? "";
    const pageRaw = Number.parseInt(searchParams.get("page") ?? "1", 10);
    return {
      query: q || undefined,
      pricing_type: pricing || undefined,
      difficulty_level: difficulty || undefined,
      page: Number.isFinite(pageRaw) && pageRaw > 0 ? pageRaw : 1,
      limit: 12,
    };
  }, [searchParams]);

  const [devPreviewActive, setDevPreviewActive] = useState(false);

  const devPreviewQueryFlag =
    searchParams.get("devMock") === "1" && isDevMockEnabled();
  const allowDevMockFallback =
    useDevMockOnServerError ||
    devPreviewQueryFlag ||
    (devPreviewActive && isDevMockEnabled());

  const {
    items,
    pagination,
    loading,
    error,
    correlationId,
    source,
    query,
    setQuery,
    refetch,
  } = usePublicProgrammes({
    initialQuery: initialQueryFromUrl,
    useDevMockOnServerError: allowDevMockFallback,
  });

  const [searchInput, setSearchInput] = useState(query.query ?? "");

  useEffect(() => {
    setSearchInput(query.query ?? "");
  }, [query]);

  const syncUrlParams = useCallback(
    (next: PublicProgrammesQuery) => {
      const params = new URLSearchParams();
      if (next.query) params.set("q", next.query);
      if (next.pricing_type) params.set("pricing_type", next.pricing_type);
      if (next.difficulty_level) params.set("difficulty_level", next.difficulty_level);
      if (next.page && next.page > 1) params.set("page", String(next.page));
      if (devPreviewQueryFlag) params.set("devMock", "1");
      const qs = params.toString();
      router.replace(qs ? `${pathname}?${qs}` : pathname, { scroll: false });
    },
    [devPreviewQueryFlag, pathname, router],
  );

  const applyQuery = useCallback(
    (next: PublicProgrammesQuery) => {
      setQuery(next);
      syncUrlParams(next);
    },
    [setQuery, syncUrlParams],
  );

  const handleSearchSubmit = useCallback(
    (submitted: string) => {
      const trimmed = submitted.trim();
      applyQuery({
        ...query,
        query: trimmed || undefined,
        page: 1,
      });
    },
    [applyQuery, query],
  );

  const handleClearAll = useCallback(() => {
    setSearchInput("");
    applyQuery({ page: 1, limit: 12 });
  }, [applyQuery]);

  const handlePricingChange = useCallback(
    (nextPricing: string) => {
      applyQuery({
        ...query,
        pricing_type: nextPricing || undefined,
        page: 1,
      });
    },
    [applyQuery, query],
  );

  const handleDifficultyChange = useCallback(
    (nextDifficulty: string) => {
      applyQuery({
        ...query,
        difficulty_level: nextDifficulty || undefined,
        page: 1,
      });
    },
    [applyQuery, query],
  );

  const handleApplyFilters = useCallback(() => {
    applyQuery({
      ...query,
      query: searchInput.trim() || undefined,
      page: 1,
    });
  }, [applyQuery, query, searchInput]);

  const filterGroups = useMemo<PublicFilterGroup[]>(() => {
    return [
      {
        id: "pricing",
        type: "radio",
        name: "programme-pricing",
        title: "Price",
        icon: <Tag className="h-4 w-4 text-[var(--ph-color-slate-blue)]" aria-hidden="true" />,
        options: PRICING_OPTIONS,
        value: query.pricing_type ?? "",
        onChange: handlePricingChange,
      },
      {
        id: "difficulty",
        type: "select",
        title: "Level",
        icon: (
          <GraduationCap
            className="h-4 w-4 text-[var(--ph-color-slate-blue)]"
            aria-hidden="true"
          />
        ),
        options: DIFFICULTY_OPTIONS,
        value: query.difficulty_level ?? "",
        onChange: handleDifficultyChange,
      },
      {
        id: "unsupported-catalogue-filters",
        type: "checkbox",
        title: "Topic & Audience",
        disabled: true,
        unavailableNote:
          "Topic category, audience, and duration filters are pending backend API support.",
        selectedValues: [],
        onToggle: () => {},
        options: [
          { value: "stress", label: "Stress & Burnout", disabled: true },
          { value: "adults", label: "Adults (18+)", disabled: true },
        ],
      },
    ];
  }, [
    handleDifficultyChange,
    handlePricingChange,
    query.difficulty_level,
    query.pricing_type,
  ]);

  const activeFiltersCount =
    (query.query ? 1 : 0) +
    (query.pricing_type ? 1 : 0) +
    (query.difficulty_level ? 1 : 0);

  const totalCount = pagination?.total_items ?? items.length;

  return (
    <PublicPageShell surface="pearl">
      {/* 1. Hero + Search Bar */}
      <PublicHero
        eyebrow="SELF-PACED LEARNING"
        titleLevel="h1"
        title={
          <>
            Practical courses for{" "}
            <PublicAccentPhrase>everyday wellbeing.</PublicAccentPhrase>
          </>
        }
        description="Short, self-guided courses created by practitioners to help you reflect, build skills, and move at your own pace."
        artwork={
          <PublicArtwork
            variant="hero-learning"
            alt="PsychHub self-paced learning journal illustration"
          />
        }
        searchBar={
          <PublicSearchBar
            value={searchInput}
            onChange={setSearchInput}
            onSubmit={handleSearchSubmit}
            onClear={handleClearAll}
            placeholder="Search programmes by title or topic"
            label="Search learning programmes"
            buttonLabel="Search Programmes"
            loading={loading}
          />
        }
      />

      {/* 2. Catalogue 2-Column Workspace */}
      <PublicSection surface="pearl" spacing="sm">
        {source === "dev-mock" && (
          <Alert variant="warning" title="Development preview catalogue active" className="mb-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <span>
                Showing isolated development-only fixtures because the live database-backed
                programmes endpoint returned a server error. Staging and production always use live
                API responses.
              </span>
              {devPreviewActive && (
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => setDevPreviewActive(false)}
                >
                  Return to Live Error
                </Button>
              )}
            </div>
          </Alert>
        )}

        <div className="grid items-start gap-6 lg:grid-cols-[280px_1fr]">
          {/* Desktop Sidebar */}
          <div className="hidden lg:block">
            <PublicFilterSidebar
              title="Filter Programmes"
              subtitle="Refine by supported pricing and level filters"
              groups={filterGroups}
              onClearAll={handleClearAll}
              onApply={handleApplyFilters}
              clearLabel="Clear Filters"
              applyLabel="Apply Filters"
            />
          </div>

          {/* Main Catalogue Grid */}
          <div className="min-w-0 space-y-5">
            {/* Toolbar */}
            <div className="ph-glass-card flex flex-wrap items-center justify-between gap-4 rounded-[16px] px-5 py-3.5">
              <div className="flex items-center gap-3">
                <PublicMobileFilterDrawer
                  title="Filter Programmes"
                  groups={filterGroups}
                  activeCount={activeFiltersCount}
                  onClearAll={handleClearAll}
                  onApply={handleApplyFilters}
                  clearLabel="Clear Filters"
                />
                <div className="flex flex-wrap items-baseline gap-2">
                  <Heading level="h2" tone="navy" className="text-[18px]">
                    All Programmes
                  </Heading>
                  <span
                    aria-live="polite"
                    className="text-[14px] text-[var(--ph-color-text-secondary)]"
                  >
                    {loading
                      ? "Loading..."
                      : error
                        ? "(unavailable)"
                        : `${totalCount} ${totalCount === 1 ? "programme" : "programmes"} found`}
                  </span>
                </div>
              </div>

              <span className="text-[13px] text-[var(--ph-color-text-secondary)]">
                Order: Default published order
              </span>
            </div>

            {/* Active Chips */}
            {activeFiltersCount > 0 && (
              <div className="flex flex-wrap items-center gap-2">
                {query.query && (
                  <Badge variant="navy" className="gap-1.5 rounded-full px-3 py-1">
                    <span>Search: {query.query}</span>
                    <button
                      type="button"
                      aria-label="Clear search query"
                      onClick={() => {
                        setSearchInput("");
                        applyQuery({ ...query, query: undefined, page: 1 });
                      }}
                      className="ml-1 font-bold hover:opacity-80"
                    >
                      ×
                    </button>
                  </Badge>
                )}
                {query.pricing_type && (
                  <Badge variant="slate" className="gap-1.5 rounded-full px-3 py-1">
                    <span>Price: {query.pricing_type}</span>
                    <button
                      type="button"
                      aria-label="Clear price filter"
                      onClick={() => handlePricingChange("")}
                      className="ml-1 font-bold hover:opacity-80"
                    >
                      ×
                    </button>
                  </Badge>
                )}
                {query.difficulty_level && (
                  <Badge variant="slate" className="gap-1.5 rounded-full px-3 py-1">
                    <span>Level: {formatProgrammeDifficulty(query.difficulty_level)}</span>
                    <button
                      type="button"
                      aria-label="Clear level filter"
                      onClick={() => handleDifficultyChange("")}
                      className="ml-1 font-bold hover:opacity-80"
                    >
                      ×
                    </button>
                  </Badge>
                )}
                <Button variant="ghost" size="sm" onClick={handleClearAll}>
                  Clear All
                </Button>
              </div>
            )}

            {/* States */}
            {loading && <PublicListSkeleton layout="grid" count={6} />}

            {!loading && error && (
              <PublicStateBanner
                status="error"
                title="Programmes catalogue is temporarily unavailable"
                message={error.message}
                errorCode={error.errorCode}
                correlationId={correlationId ?? undefined}
                onRetry={() => void refetch(query)}
                retryLabel="Try Again"
                action={
                  error.isServerError && isDevMockEnabled() ? (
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
            )}

            {!loading && !error && items.length === 0 && (
              <PublicStateBanner
                status="empty"
                title="No matching programmes found"
                message="Try adjusting your search keywords, price, or level filter to view more programmes."
                action={
                  activeFiltersCount > 0 ? (
                    <Button variant="outline" size="md" onClick={handleClearAll}>
                      Clear Filters
                    </Button>
                  ) : undefined
                }
              />
            )}

            {!loading && !error && items.length > 0 && (
              <div className="grid gap-5 sm:grid-cols-2 xl:grid-cols-3">
                {items.map((programme) => (
                  <ProgrammeCatalogCard
                    key={programme.id}
                    programme={programme}
                    devMock={source === "dev-mock"}
                  />
                ))}
              </div>
            )}

            {/* Pagination */}
            {!loading && !error && pagination && pagination.total_pages > 1 && (
              <Pagination
                page={pagination.page}
                totalPages={pagination.total_pages}
                hasNext={pagination.has_next}
                hasPrev={pagination.has_prev}
                totalItems={pagination.total_items}
                onPageChange={(nextPage) =>
                  applyQuery({ ...query, page: nextPage })
                }
              />
            )}
          </div>
        </div>
      </PublicSection>

      {/* 3. Professional Publish CTA Banner */}
      <PublicSection surface="pearl" spacing="sm">
        <PublicCtaBanner
          variant="navy"
          contained={false}
          eyebrow="FOR PROFESSIONALS"
          title="Are you a verified professional?"
          description="Publish structured, self-paced mental wellness learning programmes for the PsychHub community."
          artwork={<PublicArtwork variant="leaf-cluster" tone="mixed" />}
          actions={
            <PublicPillLink
              href="/register?intent=professional"
              variant="gold-on-navy"
              rightIcon={<ArrowRight className="h-4 w-4" aria-hidden="true" />}
            >
              Publish a Programme
            </PublicPillLink>
          }
        />
      </PublicSection>
    </PublicPageShell>
  );
}

function ProgrammeCatalogCard({
  programme,
  devMock = false,
}: {
  programme: PublicProgrammeSummaryDTO;
  devMock?: boolean;
}) {
  const { displayName: creatorName } = parseProfessionalDisplay(
    programme.creator?.professional_title,
  );
  const priceLabel =
    programme.pricing_type === "free"
      ? "Free"
      : formatMoney(programme.price, programme.currency) ?? "Paid";
  const detailHref = devMock
    ? `/programmes/${encodeURIComponent(programme.slug)}?devMock=1`
    : `/programmes/${encodeURIComponent(programme.slug)}`;

  return (
    <article className="ph-glass-card ph-interactive-card flex flex-col overflow-hidden rounded-[18px]">
      <Link
        href={detailHref}
        className="block aspect-[16/9] w-full overflow-hidden border-b border-[var(--ph-color-border)] bg-[var(--ph-color-pearl)]"
      >
        <PublicArtwork variant="programme-cover" coverSeed={programme.slug} />
      </Link>

      <div className="flex flex-1 flex-col justify-between p-5">
        <div>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-[11px] font-bold uppercase tracking-[0.1em] text-[var(--ph-color-slate-blue)]">
              {formatProgrammeDifficulty(programme.difficulty_level)}
            </span>
            <span className="inline-flex items-center gap-1 text-[12px] text-[var(--ph-color-text-secondary)]">
              <Clock className="h-3.5 w-3.5" aria-hidden="true" />
              Self-paced
            </span>
          </div>

          <Heading level="h3" tone="navy" className="mt-2.5 text-[18px] leading-snug">
            <Link
              href={detailHref}
              className="hover:text-[var(--ph-color-slate-blue)] hover:underline underline-offset-4"
            >
              {programme.title}
            </Link>
          </Heading>

          {programme.summary && (
            <Text variant="supporting" tone="secondary" className="mt-2 line-clamp-3">
              {programme.summary}
            </Text>
          )}
        </div>

        <div className="mt-5 space-y-3 border-t border-[var(--ph-color-border)] pt-4">
          <div className="flex items-center justify-between text-[12px] text-[var(--ph-color-text-secondary)]">
            <span className="truncate">By {creatorName}</span>
            <span className="inline-flex shrink-0 items-center gap-1 font-medium text-[var(--ph-color-midnight-navy)]">
              <Layers className="h-3.5 w-3.5 text-[var(--ph-color-slate-blue)]" aria-hidden="true" />
              {programme.modules_count}{" "}
              {programme.modules_count === 1 ? "Module" : "Modules"}
            </span>
          </div>

          <div className="flex items-center justify-between gap-3">
            <span
              className={
                programme.pricing_type === "free"
                  ? "text-[16px] font-bold text-[var(--ph-ui-success-text)]"
                  : "text-[16px] font-bold text-[var(--ph-color-midnight-navy)]"
              }
            >
              {priceLabel}
            </span>

            <Link
              href={detailHref}
              className="inline-flex items-center gap-1.5 text-[14px] font-semibold text-[var(--ph-color-slate-blue)] transition-colors hover:text-[var(--ph-color-midnight-navy)]"
            >
              <BookOpen className="h-4 w-4" aria-hidden="true" />
              <span>View Programme</span>
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </Link>
          </div>
        </div>
      </div>
    </article>
  );
}
