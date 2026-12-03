import { PsychHubApiClient, apiClient } from "@/lib/api";
import type {
  ApiResult,
  FilterCapabilityMetadata,
  PaginatedApiResult,
} from "@/types/api";
import type {
  LessonPreviewDTO,
  PublicProgrammeAccessDTO,
  PublicProgrammeDetailDTO,
  PublicProgrammeSummaryDTO,
  ProgrammeCheckoutInitDTO,
  ProgrammeCheckoutRequest,
  ProgrammeEnrolmentActionDTO,
} from "@/types/domain";

export const SUPPORTED_PROGRAMME_FILTERS = [
  "query",
  "pricing_type",
  "difficulty_level",
  "min_price",
  "max_price",
  "page",
  "limit",
] as const;

/**
 * UI filter controls shown in PUB-06 mockups that do not exist in the backend
 * GET /api/v1/programmes query schema (CONFLICT-16).
 */
export const UNSUPPORTED_PROGRAMME_FILTERS = [
  "category",
  "audience",
  "age_suitability",
  "duration",
  "sort",
] as const;

export const PROGRAMME_FILTER_CAPABILITIES: FilterCapabilityMetadata<
  (typeof SUPPORTED_PROGRAMME_FILTERS)[number],
  never,
  (typeof UNSUPPORTED_PROGRAMME_FILTERS)[number]
> = {
  supported: SUPPORTED_PROGRAMME_FILTERS,
  ignoredByBackend: [],
  unsupportedByBackend: UNSUPPORTED_PROGRAMME_FILTERS,
};

export interface PublicProgrammesQuery {
  query?: string;
  pricing_type?: "free" | "paid" | string;
  difficulty_level?:
    | "beginner"
    | "intermediate"
    | "advanced"
    | "all_levels"
    | string;
  min_price?: number;
  max_price?: number;
  page?: number;
  limit?: number;
}

export class ProgrammesService {
  readonly filterCapabilities = PROGRAMME_FILTER_CAPABILITIES;

  constructor(private readonly client: PsychHubApiClient = apiClient) {}

  listPublic(
    params: PublicProgrammesQuery = {},
    options?: { signal?: AbortSignal },
  ): Promise<PaginatedApiResult<PublicProgrammeSummaryDTO>> {
    return this.client.getPaginated<PublicProgrammeSummaryDTO>(
      "/api/v1/programmes",
      {
        signal: options?.signal,
        query: {
          query: params.query,
          pricing_type: params.pricing_type,
          difficulty_level: params.difficulty_level,
          min_price: params.min_price,
          max_price: params.max_price,
          page: params.page,
          limit: params.limit,
        },
      },
    );
  }

  getPublicDetail(
    slug: string,
    options?: { signal?: AbortSignal },
  ): Promise<ApiResult<PublicProgrammeDetailDTO>> {
    return this.client.get<PublicProgrammeDetailDTO>(
      `/api/v1/programmes/${encodeURIComponent(slug)}`,
      { signal: options?.signal },
    );
  }

  getAccessStatus(
    slug: string,
    options?: { signal?: AbortSignal },
  ): Promise<ApiResult<PublicProgrammeAccessDTO>> {
    return this.client.get<PublicProgrammeAccessDTO>(
      `/api/v1/programmes/${encodeURIComponent(slug)}/access`,
      { signal: options?.signal },
    );
  }

  getLessonPreview(
    slug: string,
    lessonSlug: string,
    options?: { signal?: AbortSignal },
  ): Promise<ApiResult<LessonPreviewDTO>> {
    return this.client.get<LessonPreviewDTO>(
      `/api/v1/programmes/${encodeURIComponent(slug)}/lessons/${encodeURIComponent(lessonSlug)}/preview`,
      { signal: options?.signal },
    );
  }

  /**
   * Enrols the authenticated learner in a free published programme.
   * Requires active session cookie (`require_active_principal`); returns 401 when unauthenticated.
   */
  enrollFree(
    slug: string,
    options?: { signal?: AbortSignal },
  ): Promise<ApiResult<ProgrammeEnrolmentActionDTO>> {
    return this.client.post<ProgrammeEnrolmentActionDTO>(
      `/api/v1/programmes/${encodeURIComponent(slug)}/enroll`,
      undefined,
      { signal: options?.signal },
    );
  }

  /**
   * Initiates checkout for a paid published programme (creates pending FinancialObligation).
   * Never grants entitlement directly; returns 401 when unauthenticated.
   */
  createCheckout(
    slug: string,
    payload?: ProgrammeCheckoutRequest,
    options?: { signal?: AbortSignal },
  ): Promise<ApiResult<ProgrammeCheckoutInitDTO>> {
    return this.client.post<
      ProgrammeCheckoutInitDTO,
      ProgrammeCheckoutRequest | undefined
    >(
      `/api/v1/programmes/${encodeURIComponent(slug)}/checkout`,
      payload,
      {
        signal: options?.signal,
        idempotencyKey: payload?.idempotency_key ?? undefined,
      },
    );
  }
}

export const programmesService = new ProgrammesService();
