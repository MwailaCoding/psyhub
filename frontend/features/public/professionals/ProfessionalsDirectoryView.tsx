"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import {
  ArrowRight,
  Clock,
  ShieldCheck,
  Sparkles,
  Tag,
} from "lucide-react";
import { PublicArtwork } from "@/components/public/PublicArtwork";
import { PublicHero, PublicAccentPhrase } from "@/components/public/PublicHero";
import { PublicPageShell } from "@/components/public/PublicPageShell";
import { PublicSection } from "@/components/public/PublicSection";
import { PublicSearchBar } from "@/components/public/PublicSearchBar";
import {
  PublicFilterSidebar,
  type PublicFilterGroup,
} from "@/components/public/PublicFilterSidebar";
import { PublicMobileFilterDrawer } from "@/components/public/PublicMobileFilterDrawer";
import { PublicPortraitAvatar } from "@/components/public/PublicPortraitAvatar";
import {
  PublicListSkeleton,
  PublicStateBanner,
} from "@/components/public/PublicStateBanner";
import { Alert } from "@/components/ui/Alert";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Pagination } from "@/components/ui/Pagination";
import { Heading, Text } from "@/components/ui/Typography";
import { useProfessionalCategories, usePublicProfessionals } from "@/hooks";
import { isDevMockEnabled, type PublicProfessionalsQuery } from "@/services";
import type { PublicProfessionalItemDTO } from "@/types/domain";
import {
  formatMoney,
  parseProfessionalDisplay,
} from "@/features/public/shared/format";

type PriceBand = "" | "under_2500" | "2500_4000" | "above_4000";

const PRICE_BAND_OPTIONS: { value: PriceBand; label: string; min?: number; max?: number }[] = [
  { value: "", label: "All session fees" },
  { value: "under_2500", label: "Up to KES 2,500", max: 2500 },
  { value: "2500_4000", label: "KES 2,501 – 4,000", min: 2501, max: 4000 },
  { value: "above_4000", label: "Above KES 4,000", min: 4001 },
];

function inferPriceBand(min?: number, max?: number): PriceBand {
  if (min === undefined && max === 2500) return "under_2500";
  if (min === 2501 && max === 4000) return "2500_4000";
  if (min === 4001 && max === undefined) return "above_4000";
  return "";
}

export interface ProfessionalsDirectoryViewProps {
  /** Override for isolated dev/test populated previews when backend returns 500. */
  useDevMockOnServerError?: boolean;
}

/**
 * PUB-04 Professional Directory (`/professionals`).
 * Reproduces `PUB-04_professional-directory.png` while preserving strict filter
 * capability honesty (`CONFLICT-16` / `RISK-18`) and genuine API error reporting (`CONFLICT-17`).
 */
export function ProfessionalsDirectoryView({
  useDevMockOnServerError = false,
}: ProfessionalsDirectoryViewProps) {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();

  const initialQueryFromUrl = useMemo<PublicProfessionalsQuery>(() => {
    const q = searchParams.get("q") ?? searchParams.get("query") ?? "";
    const pageRaw = Number.parseInt(searchParams.get("page") ?? "1", 10);
    const minRaw = searchParams.get("min_price");
    const maxRaw = searchParams.get("max_price");
    return {
      query: q || undefined,
      min_price: minRaw ? Number(minRaw) : undefined,
      max_price: maxRaw ? Number(maxRaw) : undefined,
      page: Number.isFinite(pageRaw) && pageRaw > 0 ? pageRaw : 1,
      limit: 10,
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
  } = usePublicProfessionals({
    initialQuery: initialQueryFromUrl,
    useDevMockOnServerError: allowDevMockFallback,
  });

  const { categories } = useProfessionalCategories();

  const [searchInput, setSearchInput] = useState(query.query ?? "");
  const [priceBand, setPriceBand] = useState<PriceBand>(() =>
    inferPriceBand(query.min_price, query.max_price),
  );

  useEffect(() => {
    setSearchInput(query.query ?? "");
    setPriceBand(inferPriceBand(query.min_price, query.max_price));
  }, [query]);

  const syncUrlParams = useCallback(
    (next: PublicProfessionalsQuery) => {
      const params = new URLSearchParams();
      if (next.query) params.set("q", next.query);
      if (next.min_price !== undefined) params.set("min_price", String(next.min_price));
      if (next.max_price !== undefined) params.set("max_price", String(next.max_price));
      if (next.page && next.page > 1) params.set("page", String(next.page));
      if (devPreviewQueryFlag) params.set("devMock", "1");
      const qs = params.toString();
      router.replace(qs ? `${pathname}?${qs}` : pathname, { scroll: false });
    },
    [devPreviewQueryFlag, pathname, router],
  );

  const applyQuery = useCallback(
    (next: PublicProfessionalsQuery) => {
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
    setPriceBand("");
    applyQuery({ page: 1, limit: 10 });
  }, [applyQuery]);

  const handleApplyFilters = useCallback(() => {
    const band = PRICE_BAND_OPTIONS.find((opt) => opt.value === priceBand);
    applyQuery({
      ...query,
      query: searchInput.trim() || undefined,
      min_price: band?.min,
      max_price: band?.max,
      page: 1,
    });
  }, [applyQuery, priceBand, query, searchInput]);

  const handlePriceBandChange = useCallback(
    (nextBand: string) => {
      const typed = nextBand as PriceBand;
      setPriceBand(typed);
      const band = PRICE_BAND_OPTIONS.find((opt) => opt.value === typed);
      applyQuery({
        ...query,
        min_price: band?.min,
        max_price: band?.max,
        page: 1,
      });
    },
    [applyQuery, query],
  );

  const filterGroups = useMemo<PublicFilterGroup[]>(() => {
    return [
      {
        id: "price-band",
        type: "radio",
        name: "professional-price-band",
        title: "Session Fee",
        icon: <Tag className="h-4 w-4 text-[var(--ph-color-slate-blue)]" aria-hidden="true" />,
        options: PRICE_BAND_OPTIONS.map((opt) => ({
          value: opt.value,
          label: opt.label,
        })),
        value: priceBand,
        onChange: handlePriceBandChange,
      },
      {
        id: "specialty",
        type: "checkbox",
        title: "Specialty",
        icon: <Sparkles className="h-4 w-4 text-[var(--ph-color-slate-blue)]" aria-hidden="true" />,
        disabled: true,
        unavailableNote:
          "Specialty filtering is currently ignored by the directory API; use keyword search above.",
        selectedValues: [],
        onToggle: () => {},
        initialVisibleCount: 4,
        options:
          categories.length > 0
            ? categories.map((cat) => ({
                value: cat.slug,
                label: cat.name,
                disabled: true,
              }))
            : [
                { value: "clinical", label: "Clinical Psychology", disabled: true },
                { value: "counselling", label: "Counselling Psychology", disabled: true },
              ],
      },
      {
        id: "location",
        type: "select",
        title: "Location & Delivery",
        disabled: true,
        unavailableNote:
          "Location and service-type filters are pending backend API support.",
        placeholder: "All locations",
        options: [{ value: "online", label: "Online consultations" }],
        value: "",
        onChange: () => {},
      },
    ];
  }, [categories, handlePriceBandChange, priceBand]);

  const activeFiltersCount =
    (query.query ? 1 : 0) + (priceBand ? 1 : 0);

  const totalCount = pagination?.total_items ?? items.length;

  return (
    <PublicPageShell surface="pearl">
      {/* 1. Directory Hero + Search Bar */}
      <PublicHero
        eyebrow="PROFESSIONAL DIRECTORY"
        titleLevel="h1"
        title={
          <>
            Meet practitioners who{" "}
            <PublicAccentPhrase>fit your needs.</PublicAccentPhrase>
          </>
        }
        description="Browse practitioner profiles, read about their approach, and compare consultation options before choosing."
        artwork={
          <PublicArtwork
            variant="hero-directory"
            alt="PsychHub practitioner profile directory illustration"
          />
        }
        searchBar={
          <PublicSearchBar
            value={searchInput}
            onChange={setSearchInput}
            onSubmit={handleSearchSubmit}
            onClear={handleClearAll}
            placeholder="Search by name, specialty or keyword"
            label="Search professionals"
            buttonLabel="Search"
            loading={loading}
          />
        }
      />

      {/* 2. Main 2-Column Workspace */}
      <PublicSection surface="pearl" spacing="sm">
        {source === "dev-mock" && (
          <Alert variant="warning" title="Development preview data active" className="mb-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <span>
                Showing isolated development-only fixtures because the live database-backed
                directory returned a server error. Staging and production always display live API
                responses.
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
          {/* Left Desktop Sidebar */}
          <div className="hidden lg:block">
            <PublicFilterSidebar
              title="Filter Professionals"
              subtitle="Refine by supported directory options"
              groups={filterGroups}
              onClearAll={handleClearAll}
              onApply={handleApplyFilters}
              clearLabel="Clear All"
              applyLabel="Apply Filters"
            />
          </div>

          {/* Main Results Column */}
          <div className="min-w-0 space-y-5">
            {/* Toolbar & Live Count */}
            <div className="ph-glass-card flex flex-wrap items-center justify-between gap-4 rounded-[16px] px-5 py-3.5">
              <div className="flex items-center gap-3">
                <PublicMobileFilterDrawer
                  title="Filter Professionals"
                  groups={filterGroups}
                  activeCount={activeFiltersCount}
                  onClearAll={handleClearAll}
                  onApply={handleApplyFilters}
                />
                <p
                  aria-live="polite"
                  className="text-[15px] font-semibold text-[var(--ph-color-midnight-navy)]"
                >
                  {loading
                    ? "Loading professionals..."
                    : error
                      ? "Directory unavailable"
                      : `${totalCount} ${totalCount === 1 ? "Professional" : "Professionals"} found`}
                </p>
              </div>

              <div className="flex items-center gap-2 text-[13px] text-[var(--ph-color-text-secondary)]">
                <span>Order: Default directory relevance</span>
              </div>
            </div>

            {/* Active Filter Chips */}
            {activeFiltersCount > 0 && (
              <div className="flex flex-wrap items-center gap-2">
                {query.query && (
                  <Badge variant="navy" className="gap-1.5 rounded-full px-3 py-1">
                    <span>Search: {query.query}</span>
                    <button
                      type="button"
                      aria-label="Clear search term"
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
                {priceBand && (
                  <Badge variant="slate" className="gap-1.5 rounded-full px-3 py-1">
                    <span>
                      Fee:{" "}
                      {PRICE_BAND_OPTIONS.find((o) => o.value === priceBand)?.label}
                    </span>
                    <button
                      type="button"
                      aria-label="Clear fee filter"
                      onClick={() => handlePriceBandChange("")}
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

            {/* Loading / Error / Empty / Results */}
            {loading && <PublicListSkeleton layout="list" count={3} />}

            {!loading && error && (
              <PublicStateBanner
                status="error"
                title="Professional directory is temporarily unavailable"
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
                title="No matching professionals found"
                message="Try broadening your search keywords or clearing your price range filter."
                action={
                  activeFiltersCount > 0 ? (
                    <Button variant="outline" size="md" onClick={handleClearAll}>
                      Clear filters
                    </Button>
                  ) : undefined
                }
              />
            )}

            {!loading && !error && items.length > 0 && (
              <div className="space-y-4">
                {items.map((item) => (
                  <ProfessionalDirectoryCard
                    key={item.id}
                    item={item}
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
    </PublicPageShell>
  );
}

function ProfessionalDirectoryCard({
  item,
  devMock = false,
}: {
  item: PublicProfessionalItemDTO;
  devMock?: boolean;
}) {
  const { displayName, roleSubtitle } = parseProfessionalDisplay(
    item.professional_title,
  );
  const formattedRate = formatMoney(item.default_hourly_rate, item.currency);
  const profileSlugOrId = item.slug || item.id;
  const profileHref = devMock
    ? `/professionals/${encodeURIComponent(profileSlugOrId)}?devMock=1`
    : `/professionals/${encodeURIComponent(profileSlugOrId)}`;

  return (
    <article className="ph-glass-card ph-interactive-card rounded-[18px] p-5 sm:p-6">
      <div className="grid items-start gap-5 md:grid-cols-[auto_1fr_auto]">
        {/* Portrait Avatar or Monogram */}
        <PublicPortraitAvatar
          name={displayName}
          avatarUrl={item.avatar_url}
          size="lg"
          shape="rounded"
        />

        {/* Core Practitioner Details */}
        <div className="min-w-0 space-y-2.5">
          <div className="flex flex-wrap items-center gap-2">
            <Heading level="h3" tone="navy" className="text-[20px]">
              <Link
                href={profileHref}
                className="hover:text-[var(--ph-color-slate-blue)] hover:underline underline-offset-4"
              >
                {displayName}
              </Link>
            </Heading>
            <Badge variant="success" className="inline-flex items-center gap-1 rounded-full">
              <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Verified</span>
            </Badge>
          </div>

          <p className="text-[14px] font-medium text-[var(--ph-color-slate-blue)]">
            {[roleSubtitle || item.category_name, "Online consultations"]
              .filter(Boolean)
              .join(" • ")}
          </p>

          {(item.headline || item.bio) && (
            <Text variant="supporting" tone="secondary" className="line-clamp-2">
              {item.headline || item.bio}
            </Text>
          )}

          <div className="flex flex-wrap items-center gap-3 pt-1 text-[13px] text-[var(--ph-color-text-secondary)]">
            {item.consultation_duration_minutes && (
              <span className="inline-flex items-center gap-1.5 rounded-full bg-[var(--ph-color-pearl)] px-3 py-1 font-medium text-[var(--ph-color-midnight-navy)]">
                <Clock className="h-3.5 w-3.5 text-[var(--ph-color-slate-blue)]" aria-hidden="true" />
                {item.consultation_duration_minutes} min typical session
              </span>
            )}
            {formattedRate && (
              <span className="rounded-full bg-[var(--ph-color-pearl)] px-3 py-1 font-medium text-[var(--ph-color-midnight-navy)]">
                From {formattedRate}
              </span>
            )}
          </div>
        </div>

        {/* Right Service Count & Profile CTA */}
        <div className="flex flex-row items-center justify-between gap-4 border-t border-[var(--ph-color-border)] pt-4 md:flex-col md:items-end md:border-t-0 md:border-l md:pt-0 md:pl-5">
          <div className="text-left md:text-right">
            <p className="text-[12px] font-semibold uppercase tracking-[0.06em] text-[var(--ph-color-text-secondary)]">
              Listed services
            </p>
            <p className="mt-0.5 text-[15px] font-bold text-[var(--ph-color-midnight-navy)]">
              {item.active_services_count}{" "}
              {item.active_services_count === 1 ? "service" : "services"}
            </p>
          </div>
          <Link
            href={profileHref}
            className="inline-flex min-h-[44px] items-center justify-center gap-2 rounded-full bg-[var(--ph-color-midnight-navy)] px-5 py-2.5 text-[14px] font-semibold text-white transition-colors hover:bg-[var(--ph-ui-navy-hover)]"
          >
            <span>View Profile</span>
            <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </Link>
        </div>
      </div>
    </article>
  );
}
