import { ApiClientError, PsychHubApiClient, apiClient } from "@/lib/api";
import type { ApiResult, PaginatedApiResult } from "@/types/api";
import type { NotificationDTO } from "@/types/domain";
import { isDevMockEnabled } from "./mocks/guard";
import {
  mockGetNotificationPreferences,
  type NotificationPreferencesDTO,
} from "./mocks/unavailable-endpoints";

export class NotificationsService {
  constructor(private readonly client: PsychHubApiClient = apiClient) {}

  list(params: {
    page?: number;
    page_size?: number;
    is_read?: boolean;
  } = {}): Promise<PaginatedApiResult<NotificationDTO>> {
    return this.client.getPaginated<NotificationDTO>(
      "/api/v1/communication/notifications",
      {
        query: {
          page: params.page,
          page_size: params.page_size,
          is_read: params.is_read,
        },
      },
    );
  }

  getUnreadCount(): Promise<ApiResult<{ unread_count: number }>> {
    return this.client.get<{ unread_count: number }>(
      "/api/v1/communication/notifications/unread-count",
    );
  }

  async getPreferences(): Promise<ApiResult<NotificationPreferencesDTO>> {
    try {
      return await this.client.get<NotificationPreferencesDTO>(
        "/api/v1/communication/preferences",
      );
    } catch (err) {
      if (
        err instanceof ApiClientError &&
        (err.status === 404 || err.status === 405) &&
        isDevMockEnabled()
      ) {
        return mockGetNotificationPreferences();
      }
      throw err;
    }
  }
}

export const notificationsService = new NotificationsService();
