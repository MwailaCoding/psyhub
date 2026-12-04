"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ApiClientError } from "@/lib/api";
import {
  PROGRAMME_FILTER_CAPABILITIES,
  ProgrammesService,
  isDevMockEnabled,
  isPublicPreviewEnabled,
  mockGetPublicLessonPreview,
  mockGetPublicProgrammeAccess,
  mockGetPublicProgrammeDetail,
  mockListPublicProgrammes,
  programmesService,
  type PublicProgrammesQuery,
} from "@/services";
import type { PaginationMeta } from "@/types/api";
import type {
  LessonPreviewDTO,
  PublicProgrammeAccessDTO,
  PublicProgrammeDetailDTO,
  PublicProgrammeSummaryDTO,
} from "@/types/domain";

function toApiClientError(err: unknown): ApiClientError {
  if (err instanceof ApiClientError) {
    return err;
  }
  return new ApiClientError({
    status: 0,
    errorCode: "UNKNOWN_ERROR",
    message:
      err instanceof Error ? err.message : "Failed to load programmes.",
    correlationId: "client-hook",
    isNetworkError: true,
    cause: err,
  });
}

export interface UsePublicProgrammesOptions {
  initialQuery?: PublicProgrammesQuery;
  autoFetch?: boolean;
  service?: ProgrammesService;
  /**
   * Opt-in ONLY for isolated dev-mode populated UI previews when backend DB is unavailable.
   * Strictly ignored unless `isDevMockEnabled()` returns true.
   */
  useDevMockOnServerError?: boolean;
}

export function usePublicProgrammes(
  options: UsePublicProgrammesOptions = {},
) {
  const {
    initialQuery = { page: 1, limit: 12 },
    autoFetch = true,
    service = programmesService,
    useDevMockOnServerError = false,
  } = options;

  const [query, setQuery] = useState<PublicProgrammesQuery>(initialQuery);
  const [items, setItems] = useState<PublicProgrammeSummaryDTO[]>([]);
  const [pagination, setPagination] = useState<PaginationMeta | null>(null);
  const [loading, setLoading] = useState<boolean>(autoFetch);
  const [error, setError] = useState<ApiClientError | null>(null);
  const [correlationId, setCorrelationId] = useState<string | null>(null);
  const [source, setSource] = useState<"live" | "dev-mock" | "preview" | null>(null);

  const abortRef = useRef<AbortController | null>(null);

  const fetchProgrammes = useCallback(
    async (overrideQuery?: PublicProgrammesQuery) => {
      abortRef.current?.abort();
      const controller = new AbortController();
      abortRef.current = controller;

      const activeQuery = overrideQuery ?? query;
      setLoading(true);
      setError(null);

      if (isPublicPreviewEnabled()) {
        const previewRes = mockListPublicProgrammes(activeQuery);
        setItems(previewRes.items);
        setPagination(previewRes.pagination);
        setCorrelationId(previewRes.correlationId);
        setSource(previewRes.source);
        setLoading(false);
        return;
      }

      try {
        const res = await service.listPublic(activeQuery, {
          signal: controller.signal,
        });
        if (controller.signal.aborted) return;
        setItems(res.items);
        setPagination(res.pagination);
        setCorrelationId(res.correlationId);
        setSource(res.source);
      } catch (err) {
        if (controller.signal.aborted) return;
        const apiErr = toApiClientError(err);
        if (
          useDevMockOnServerError &&
          apiErr.isServerError &&
          isDevMockEnabled()
        ) {
          const mockRes = mockListPublicProgrammes(activeQuery);
          setItems(mockRes.items);
          setPagination(mockRes.pagination);
          setCorrelationId(mockRes.correlationId);
          setSource(mockRes.source);
          setError(null);
        } else {
          setItems([]);
          setPagination(null);
          setCorrelationId(apiErr.correlationId);
          setSource("live");
          setError(apiErr);
        }
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      }
    },
    [query, service, useDevMockOnServerError],
  );

  useEffect(() => {
    if (!autoFetch) {
      return undefined;
    }
    void fetchProgrammes(query);
    return () => {
      abortRef.current?.abort();
    };
  }, [autoFetch, fetchProgrammes, query]);

  return {
    items,
    pagination,
    loading,
    error,
    correlationId,
    source,
    query,
    setQuery,
    refetch: fetchProgrammes,
    filterCapabilities: PROGRAMME_FILTER_CAPABILITIES,
  };
}

export interface UsePublicProgrammeDetailOptions {
  autoFetch?: boolean;
  checkAccess?: boolean;
  service?: ProgrammesService;
  useDevMockOnServerError?: boolean;
}

export function usePublicProgrammeDetail(
  slug: string,
  options: UsePublicProgrammeDetailOptions = {},
) {
  const {
    autoFetch = true,
    checkAccess = true,
    service = programmesService,
    useDevMockOnServerError = false,
  } = options;

  const [programme, setProgramme] = useState<PublicProgrammeDetailDTO | null>(
    null,
  );
  const [access, setAccess] = useState<PublicProgrammeAccessDTO | null>(null);
  const [loading, setLoading] = useState<boolean>(autoFetch && Boolean(slug));
  const [error, setError] = useState<ApiClientError | null>(null);
  const [correlationId, setCorrelationId] = useState<string | null>(null);
  const [source, setSource] = useState<"live" | "dev-mock" | "preview" | null>(null);

  const abortRef = useRef<AbortController | null>(null);

  const fetchDetail = useCallback(async () => {
    if (!slug) return;
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setLoading(true);
    setError(null);

    if (isPublicPreviewEnabled()) {
      const previewRes = mockGetPublicProgrammeDetail(slug);
      if (previewRes) {
        setProgramme(previewRes.data);
        setCorrelationId(previewRes.correlationId);
        setSource(previewRes.source);
        setAccess(checkAccess ? mockGetPublicProgrammeAccess().data : null);
        setError(null);
      } else {
        const notFoundErr = new ApiClientError({
          status: 404,
          errorCode: "NOT_FOUND",
          message: "Programme was not found.",
          correlationId: "preview-not-found",
        });
        setProgramme(null);
        setAccess(null);
        setCorrelationId(notFoundErr.correlationId);
        setSource("preview");
        setError(notFoundErr);
      }
      setLoading(false);
      return;
    }

    try {
      const detailRes = await service.getPublicDetail(slug, {
        signal: controller.signal,
      });
      if (controller.signal.aborted) return;

      setProgramme(detailRes.data);
      setCorrelationId(detailRes.correlationId);
      setSource(detailRes.source);

      if (checkAccess) {
        try {
          const accessRes = await service.getAccessStatus(slug, {
            signal: controller.signal,
          });
          if (!controller.signal.aborted) {
            setAccess(accessRes.data);
          }
        } catch {
          if (!controller.signal.aborted) {
            setAccess(null);
          }
        }
      }
    } catch (err) {
      if (controller.signal.aborted) return;
      const apiErr = toApiClientError(err);
      if (
        useDevMockOnServerError &&
        apiErr.isServerError &&
        isDevMockEnabled()
      ) {
        const mockRes = mockGetPublicProgrammeDetail(slug);
        if (mockRes) {
          setProgramme(mockRes.data);
          setCorrelationId(mockRes.correlationId);
          setSource(mockRes.source);
          setAccess({
            has_access: false,
            is_entitled: false,
            reason: "unauthenticated",
            enrolment_id: null,
            enrolment_status: null,
          });
          setError(null);
          return;
        }
      }
      setProgramme(null);
      setAccess(null);
      setCorrelationId(apiErr.correlationId);
      setSource("live");
      setError(apiErr);
    } finally {
      if (!controller.signal.aborted) {
        setLoading(false);
      }
    }
  }, [checkAccess, service, slug, useDevMockOnServerError]);

  const fetchLessonPreview = useCallback(
    async (lessonSlug: string): Promise<LessonPreviewDTO> => {
      if (isPublicPreviewEnabled()) {
        const previewRes = mockGetPublicLessonPreview(slug, lessonSlug);
        if (previewRes) {
          return previewRes.data;
        }
        throw new ApiClientError({
          status: 404,
          errorCode: "NOT_FOUND",
          message: "Lesson preview is currently unavailable.",
          correlationId: "preview-lesson-not-found",
        });
      }
      const res = await service.getLessonPreview(slug, lessonSlug);
      return res.data;
    },
    [service, slug],
  );

  useEffect(() => {
    if (!autoFetch || !slug) {
      return undefined;
    }
    void fetchDetail();
    return () => {
      abortRef.current?.abort();
    };
  }, [autoFetch, fetchDetail, slug]);

  return {
    programme,
    access,
    loading,
    error,
    isNotFound: error?.isNotFoundError ?? false,
    correlationId,
    source,
    refetch: fetchDetail,
    fetchLessonPreview,
  };
}
