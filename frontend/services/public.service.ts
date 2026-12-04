import { ApiClientError, PsychHubApiClient, apiClient } from "@/lib/api";
import type { ApiResult } from "@/types/api";
import type {
  ActiveAnnouncementDTO,
  ContactEnquiryRequest,
  ContactEnquiryResponseDTO,
  PrivacyNoticeVersionDTO,
  PublicFaqItemDTO,
  PublicPrivacyNoticeStatusDTO,
} from "@/types/domain";
import { isDevMockEnabled, isPublicPreviewEnabled } from "./mocks/guard";
import {
  mockListPublicFaqs,
  mockSubmitContactEnquiry,
} from "./mocks/public-website";

export type PublicAnnouncementCohort = "all" | "professionals" | "clients";

export class PublicService {
  constructor(private readonly client: PsychHubApiClient = apiClient) {}

  /**
   * Fetches active platform announcements for public cohorts.
   * Note: Public website callers must never request the `staff` cohort.
   */
  listAnnouncements(
    cohort: PublicAnnouncementCohort = "all",
    options?: { signal?: AbortSignal },
  ): Promise<ApiResult<ActiveAnnouncementDTO[]>> {
    return this.client.get<ActiveAnnouncementDTO[]>(
      "/api/v1/administration/announcements/active",
      {
        signal: options?.signal,
        query: { cohort },
      },
    );
  }

  /**
   * Submits a public contact enquiry (`POST /api/v1/public/contact`).
   *
   * Because the backend lacks this route (404), this method ALWAYS throws the
   * real ApiClientError by default. It ONLY returns a dev-mock acknowledgement
   * if BOTH `options.useDevMock === true` AND `isDevMockEnabled()` are true.
   * Never fakes submission success in staging or production.
   */
  async submitContactEnquiry(
    payload: ContactEnquiryRequest,
    options?: { useDevMock?: boolean; signal?: AbortSignal },
  ): Promise<ApiResult<ContactEnquiryResponseDTO>> {
    if (isPublicPreviewEnabled()) {
      return mockSubmitContactEnquiry(payload);
    }
    try {
      return await this.client.post<
        ContactEnquiryResponseDTO,
        ContactEnquiryRequest
      >("/api/v1/public/contact", payload, { signal: options?.signal });
    } catch (err) {
      if (
        err instanceof ApiClientError &&
        err.isNotFoundError &&
        options?.useDevMock === true &&
        isDevMockEnabled()
      ) {
        return mockSubmitContactEnquiry(payload);
      }
      throw err;
    }
  }

  /**
   * Queries `GET /api/v1/administration/privacy-notices/active`.
   *
   * Handles HTTP 401 UNAUTHORIZED (expected for anonymous visitors) and 404
   * cleanly without throwing an unhandled crash, returning structured status
   * metadata so PUB-11 can render the approved v0.1 baseline notice honestly.
   */
  async getActivePrivacyNotice(options?: {
    signal?: AbortSignal;
  }): Promise<ApiResult<PublicPrivacyNoticeStatusDTO>> {
    if (isPublicPreviewEnabled()) {
      return {
        data: {
          available: false,
          requiresAuth: false,
          notice: null,
          statusCode: 200,
          correlationId: "preview-privacy-notice",
        },
        status: 200,
        correlationId: "preview-privacy-notice",
        source: "preview",
      };
    }
    try {
      const res = await this.client.get<PrivacyNoticeVersionDTO>(
        "/api/v1/administration/privacy-notices/active",
        { signal: options?.signal },
      );

      return {
        data: {
          available: true,
          requiresAuth: false,
          notice: res.data,
          statusCode: res.status,
          correlationId: res.correlationId,
        },
        status: res.status,
        correlationId: res.correlationId,
        meta: res.meta,
        source: res.source,
      };
    } catch (err) {
      if (err instanceof ApiClientError && err.isAuthError) {
        return {
          data: {
            available: false,
            requiresAuth: true,
            notice: null,
            statusCode: err.status,
            errorCode: err.errorCode,
            message: err.message,
            correlationId: err.correlationId,
          },
          status: err.status,
          correlationId: err.correlationId,
          source: "live",
        };
      }
      if (err instanceof ApiClientError && err.isNotFoundError) {
        return {
          data: {
            available: false,
            requiresAuth: false,
            notice: null,
            statusCode: err.status,
            errorCode: err.errorCode,
            message: err.message,
            correlationId: err.correlationId,
          },
          status: err.status,
          correlationId: err.correlationId,
          source: "live",
        };
      }
      throw err;
    }
  }

  /**
   * Queries `GET /api/v1/public/faqs` (currently 404 in backend).
   * Only returns dev-mock FAQs when BOTH `options.useDevMock === true` AND
   * `isDevMockEnabled()` are true; otherwise throws the real ApiClientError.
   */
  async listFaqs(options?: {
    useDevMock?: boolean;
    signal?: AbortSignal;
  }): Promise<ApiResult<PublicFaqItemDTO[]>> {
    try {
      return await this.client.get<PublicFaqItemDTO[]>("/api/v1/public/faqs", {
        signal: options?.signal,
      });
    } catch (err) {
      if (
        err instanceof ApiClientError &&
        err.isNotFoundError &&
        options?.useDevMock === true &&
        isDevMockEnabled()
      ) {
        return mockListPublicFaqs();
      }
      throw err;
    }
  }
}

export const publicService = new PublicService();
