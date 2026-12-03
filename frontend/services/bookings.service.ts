import { PsychHubApiClient, apiClient } from "@/lib/api";
import type { ApiResult, PaginatedApiResult } from "@/types/api";
import type { BookingSummaryDTO } from "@/types/domain";

export interface BookingsListQuery {
  status_filter?: string;
  booking_type?: string;
  from_date?: string;
  to_date?: string;
  page?: number;
  limit?: number;
}

export class BookingsService {
  constructor(private readonly client: PsychHubApiClient = apiClient) {}

  listBookings(
    params: BookingsListQuery = {},
  ): Promise<PaginatedApiResult<BookingSummaryDTO>> {
    return this.client.getPaginated<BookingSummaryDTO>("/api/v1/bookings", {
      query: {
        status_filter: params.status_filter,
        booking_type: params.booking_type,
        from_date: params.from_date,
        to_date: params.to_date,
        page: params.page,
        limit: params.limit,
      },
    });
  }

  getAvailableSlots(params: {
    professionalId: string;
    serviceId: string;
    startDate: string;
    endDate: string;
  }): Promise<ApiResult<Record<string, unknown>>> {
    return this.client.get<Record<string, unknown>>(
      `/api/v1/availability/professionals/${encodeURIComponent(params.professionalId)}/slots`,
      {
        query: {
          service_id: params.serviceId,
          start_date: params.startDate,
          end_date: params.endDate,
        },
      },
    );
  }
}

export const bookingsService = new BookingsService();
