"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ApiClientError } from "@/lib/api";
import {
  PROFESSIONAL_FILTER_CAPABILITIES,
  ProfessionalsService,
  isDevMockEnabled,
  isPublicPreviewEnabled,
  mockGetProfessionalCategories,
  mockGetPublicProfessionalDetail,
  mockListPublicProfessionals,
  professionalsService,
  type PublicProfessionalsQuery,
} from "@/services";
import type { PaginationMeta } from "@/types/api";
import type {
  ProfessionalCategoryDTO,
  PublicProfessionalDetailDTO,
  PublicProfessionalItemDTO,
} from "@/types/domain";

function toApiClientError(err: unknown): ApiClientError {
  if (err instanceof ApiClientError) {
    return err;
  }
  return new ApiClientError({
    status: 0,
    errorCode: "UNKNOWN_ERROR",
    message:
      err instanceof Error ? err.message : "Failed to load professionals.",
    correlationId: "client-hook",
    isNetworkError: true,
    cause: err,
  });
}

export interface UsePublicProfessionalsOptions {
  initialQuery?: PublicProfessionalsQuery;
  autoFetch?: boolean;
  service?: ProfessionalsService;
  /**
   * Opt-in ONLY for isolated dev-mode populated UI previews when backend DB is unavailable.
   * Strictly ignored unless `isDevMockEnabled()` returns true.
   */
  useDevMockOnServerError?: boolean;
}

export function usePublicProfessionals(
  options: UsePublicProfessionalsOptions = {},
) {
  const {
    initialQuery = { page: 1, limit: 10 },
    autoFetch = true,
    service = professionalsService,
    useDevMockOnServerError = false,
  } = options;

  const [query, setQuery] = useState<PublicProfessionalsQuery>(initialQuery);
  const [items, setItems] = useState<PublicProfessionalItemDTO[]>([]);
  const [pagination, setPagination] = useState<PaginationMeta | null>(null);
  const [loading, setLoading] = useState<boolean>(autoFetch);
  const [error, setError] = useState<ApiClientError | null>(null);
  const [correlationId, setCorrelationId] = useState<string | null>(null);
  const [source, setSource] = useState<"live" | "dev-mock" | "preview" | null>(null);

  const abortRef = useRef<AbortController | null>(null);

  const fetchProfessionals = useCallback(
    async (overrideQuery?: PublicProfessionalsQuery) => {
      abortRef.current?.abort();
      const controller = new AbortController();
      abortRef.current = controller;

      const activeQuery = overrideQuery ?? query;
      setLoading(true);
      setError(null);

      if (isPublicPreviewEnabled()) {
        const previewRes = mockListPublicProfessionals(activeQuery);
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
          const mockRes = mockListPublicProfessionals(activeQuery);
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
    void fetchProfessionals(query);
    return () => {
      abortRef.current?.abort();
    };
  }, [autoFetch, fetchProfessionals, query]);

  return {
    items,
    pagination,
    loading,
    error,
    correlationId,
    source,
    query,
    setQuery,
    refetch: fetchProfessionals,
    filterCapabilities: PROFESSIONAL_FILTER_CAPABILITIES,
  };
}

export interface UsePublicProfessionalDetailOptions {
  autoFetch?: boolean;
  service?: ProfessionalsService;
  useDevMockOnServerError?: boolean;
}

export function usePublicProfessionalDetail(
  slugOrId: string,
  options: UsePublicProfessionalDetailOptions = {},
) {
  const {
    autoFetch = true,
    service = professionalsService,
    useDevMockOnServerError = false,
  } = options;

  const [professional, setProfessional] =
    useState<PublicProfessionalDetailDTO | null>(null);
  const [loading, setLoading] = useState<boolean>(autoFetch && Boolean(slugOrId));
  const [error, setError] = useState<ApiClientError | null>(null);
  const [correlationId, setCorrelationId] = useState<string | null>(null);
  const [source, setSource] = useState<"live" | "dev-mock" | "preview" | null>(null);

  const abortRef = useRef<AbortController | null>(null);

  const fetchDetail = useCallback(async () => {
    if (!slugOrId) return;
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setLoading(true);
    setError(null);

    if (isPublicPreviewEnabled()) {
      const previewRes = mockGetPublicProfessionalDetail(slugOrId);
      if (previewRes) {
        setProfessional(previewRes.data);
        setCorrelationId(previewRes.correlationId);
        setSource(previewRes.source);
        setError(null);
      } else {
        const notFoundErr = new ApiClientError({
          status: 404,
          errorCode: "NOT_FOUND",
          message: "Professional profile was not found.",
          correlationId: "preview-not-found",
        });
        setProfessional(null);
        setCorrelationId(notFoundErr.correlationId);
        setSource("preview");
        setError(notFoundErr);
      }
      setLoading(false);
      return;
    }

    try {
      const res = await service.getPublicDetail(slugOrId, {
        signal: controller.signal,
      });
      if (controller.signal.aborted) return;
      setProfessional(res.data);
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
        const mockRes = mockGetPublicProfessionalDetail(slugOrId);
        if (mockRes) {
          setProfessional(mockRes.data);
          setCorrelationId(mockRes.correlationId);
          setSource(mockRes.source);
          setError(null);
          return;
        }
      }
      setProfessional(null);
      setCorrelationId(apiErr.correlationId);
      setSource("live");
      setError(apiErr);
    } finally {
      if (!controller.signal.aborted) {
        setLoading(false);
      }
    }
  }, [service, slugOrId, useDevMockOnServerError]);

  useEffect(() => {
    if (!autoFetch || !slugOrId) {
      return undefined;
    }
    void fetchDetail();
    return () => {
      abortRef.current?.abort();
    };
  }, [autoFetch, fetchDetail, slugOrId]);

  return {
    professional,
    loading,
    error,
    isNotFound: error?.isNotFoundError ?? false,
    correlationId,
    source,
    refetch: fetchDetail,
  };
}

export function useProfessionalCategories(options?: {
  autoFetch?: boolean;
  service?: ProfessionalsService;
}) {
  const autoFetch = options?.autoFetch ?? true;
  const service = options?.service ?? professionalsService;

  const [categories, setCategories] = useState<ProfessionalCategoryDTO[]>([]);
  const [loading, setLoading] = useState<boolean>(autoFetch);
  const [error, setError] = useState<ApiClientError | null>(null);
  const [source, setSource] = useState<"live" | "dev-mock" | "preview" | null>(null);

  const fetchCategories = useCallback(async () => {
    setLoading(true);
    setError(null);
    if (isPublicPreviewEnabled()) {
      const previewRes = mockGetProfessionalCategories();
      setCategories(previewRes.data);
      setSource(previewRes.source);
      setLoading(false);
      return;
    }
    try {
      const res = await service.listCategories();
      setCategories(res.data);
      setSource(res.source);
    } catch (err) {
      const apiErr = toApiClientError(err);
      setCategories([]);
      setSource("live");
      setError(apiErr);
    } finally {
      setLoading(false);
    }
  }, [service]);

  useEffect(() => {
    if (!autoFetch) return;
    void fetchCategories();
  }, [autoFetch, fetchCategories]);

  return {
    categories,
    loading,
    error,
    source,
    refetch: fetchCategories,
  };
}
