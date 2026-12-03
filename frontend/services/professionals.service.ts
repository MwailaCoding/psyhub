import { ApiClientError, PsychHubApiClient, apiClient } from "@/lib/api";
import type { ApiResult, PaginatedApiResult } from "@/types/api";
import type {
  ProfessionalCategoryDTO,
  PublicProfessionalItemDTO,
} from "@/types/domain";
import { isDevMockEnabled } from "./mocks/guard";
import { mockGetProfessionalCategories } from "./mocks/unavailable-endpoints";

export interface PublicProfessionalsQuery {
  query?: string;
  category?: string;
  min_price?: number;
  max_price?: number;
  currency?: string;
  page?: number;
  limit?: number;
}

export class ProfessionalsService {
  constructor(private readonly client: PsychHubApiClient = apiClient) {}

  listPublic(
    params: PublicProfessionalsQuery = {},
  ): Promise<PaginatedApiResult<PublicProfessionalItemDTO>> {
    return this.client.getPaginated<PublicProfessionalItemDTO>(
      "/api/v1/public/professionals",
      {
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
  ): Promise<ApiResult<Record<string, unknown>>> {
    return this.client.get<Record<string, unknown>>(
      `/api/v1/public/professionals/${encodeURIComponent(slugOrId)}`,
    );
  }

  /**
   * Attempts live category lookup and falls back to the development-only mock
   * adapter only when dev mocks are enabled and the backend returns 404.
   */
  async listCategories(): Promise<ApiResult<ProfessionalCategoryDTO[]>> {
    try {
      return await this.client.get<ProfessionalCategoryDTO[]>(
        "/api/v1/professionals/categories",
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
