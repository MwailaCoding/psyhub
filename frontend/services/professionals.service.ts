import { ApiClientError, PsychHubApiClient, apiClient } from "@/lib/api";
import type {
  ApiResult,
  FilterCapabilityMetadata,
  PaginatedApiResult,
} from "@/types/api";
import type {
  ProfessionalCategoryDTO,
  PublicProfessionalDetailDTO,
  PublicProfessionalItemDTO,
  PublicServiceItemDTO,
} from "@/types/domain";
import { isDevMockEnabled } from "./mocks/guard";
import { mockGetProfessionalCategories } from "./mocks/unavailable-endpoints";

export const SUPPORTED_PROFESSIONAL_FILTERS = [
  "query",
  "min_price",
  "max_price",
  "page",
  "limit",
] as const;

/**
 * Accepted by OpenAPI on GET /api/v1/public/professionals, but documented as
 * backend-ignored / stubbed in INTEGRATION_RISKS.md (RISK-18, CONFLICT-16).
 */
export const IGNORED_PROFESSIONAL_FILTERS = ["category", "currency"] as const;

/**
 * UI filter controls shown in PUB-04 mockups that do not exist in the backend
 * GET /api/v1/public/professionals query schema (CONFLICT-16).
 */
export const UNSUPPORTED_PROFESSIONAL_FILTERS = [
  "practice_area",
  "location",
  "service",
  "sort",
] as const;

export const PROFESSIONAL_FILTER_CAPABILITIES: FilterCapabilityMetadata<
  (typeof SUPPORTED_PROFESSIONAL_FILTERS)[number],
  (typeof IGNORED_PROFESSIONAL_FILTERS)[number],
  (typeof UNSUPPORTED_PROFESSIONAL_FILTERS)[number]
> = {
  supported: SUPPORTED_PROFESSIONAL_FILTERS,
  ignoredByBackend: IGNORED_PROFESSIONAL_FILTERS,
  unsupportedByBackend: UNSUPPORTED_PROFESSIONAL_FILTERS,
};

export interface PublicProfessionalsQuery {
  query?: string;
  /** @deprecated Ignored/stubbed by backend (RISK-18, CONFLICT-16). */
  category?: string;
  min_price?: number;
  max_price?: number;
  /** @deprecated Ignored/stubbed by backend (RISK-18, CONFLICT-16). */
  currency?: string;
  page?: number;
  limit?: number;
}

export class ProfessionalsService {
  readonly filterCapabilities = PROFESSIONAL_FILTER_CAPABILITIES;

  constructor(private readonly client: PsychHubApiClient = apiClient) {}

  listPublic(
    params: PublicProfessionalsQuery = {},
    options?: { signal?: AbortSignal },
  ): Promise<PaginatedApiResult<PublicProfessionalItemDTO>> {
    return this.client.getPaginated<PublicProfessionalItemDTO>(
      "/api/v1/public/professionals",
      {
        signal: options?.signal,
        query: {
          query: params.query,
          category: params.category,
          min_price: params.min_price,
          max_price: params.max_price,
          currency: params.currency,
          page: params.page,
          limit: params.limit,
        },
      },
    );
  }

  getPublicDetail(
    slugOrId: string,
    options?: { signal?: AbortSignal },
  ): Promise<ApiResult<PublicProfessionalDetailDTO>> {
    return this.client.get<PublicProfessionalDetailDTO>(
      `/api/v1/public/professionals/${encodeURIComponent(slugOrId)}`,
      { signal: options?.signal },
    );
  }

  /**
   * Lists active public services for a practitioner via the public availability endpoint.
   */
  listServices(
    professionalProfileId: string,
    options?: { signal?: AbortSignal },
  ): Promise<ApiResult<PublicServiceItemDTO[]>> {
    return this.client.get<PublicServiceItemDTO[]>(
      `/api/v1/availability/professionals/${encodeURIComponent(professionalProfileId)}/services`,
      { signal: options?.signal },
    );
  }

  /**
   * Attempts live category lookup (`GET /api/v1/professionals/categories`, currently 404 in backend)
   * and falls back to the development-only mock adapter ONLY when dev mocks are enabled.
   * Never fakes categories in staging or production.
   */
  async listCategories(options?: {
    signal?: AbortSignal;
  }): Promise<ApiResult<ProfessionalCategoryDTO[]>> {
    try {
      return await this.client.get<ProfessionalCategoryDTO[]>(
        "/api/v1/professionals/categories",
        { signal: options?.signal },
      );
    } catch (err) {
      if (
        err instanceof ApiClientError &&
        err.isNotFoundError &&
        isDevMockEnabled()
      ) {
        return mockGetProfessionalCategories();
      }
      throw err;
    }
  }
}

export const professionalsService = new ProfessionalsService();
