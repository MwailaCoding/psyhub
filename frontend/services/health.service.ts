import { PsychHubApiClient, apiClient } from "@/lib/api";
import type { ApiResult } from "@/types/api";
import type { HealthLiveResponse, HealthReadyResponse } from "@/types/domain";

export class HealthService {
  constructor(private readonly client: PsychHubApiClient = apiClient) {}

  getLive(): Promise<ApiResult<HealthLiveResponse>> {
    return this.client.get<HealthLiveResponse>("/health/live");
  }

  getReady(): Promise<ApiResult<HealthReadyResponse>> {
    return this.client.get<HealthReadyResponse>("/health/ready");
  }
}

export const healthService = new HealthService();
