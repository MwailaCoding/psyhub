import { PsychHubApiClient, apiClient } from "@/lib/api";
import type { ApiResult, PaginatedApiResult } from "@/types/api";
import type { PublicProgrammeSummaryDTO } from "@/types/domain";

export interface PublicProgrammesQuery {
  query?: string;
  pricing_type?: string;
  difficulty_level?: string;
  min_price?: number;
  max_price?: number;
  page?: number;
  limit?: number;
}

export class ProgrammesService {
  constructor(private readonly client: PsychHubApiClient = apiClient) {}

  listPublic(
    params: PublicProgrammesQuery = {},
  ): Promise<PaginatedApiResult<PublicProgrammeSummaryDTO>> {
    return this.client.getPaginated<PublicProgrammeSummaryDTO>(
      "/api/v1/programmes",
      {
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

  getPublicDetail(slug: string): Promise<ApiResult<Record<string, unknown>>> {
    return this.client.get<Record<string, unknown>>(
      `/api/v1/programmes/${encodeURIComponent(slug)}`,
    );
  }
}

export const programmesService = new ProgrammesService();
