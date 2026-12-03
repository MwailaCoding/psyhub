import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { usePublicProfessionals } from "@/hooks/use-public-professionals";
import { usePublicProgrammes } from "@/hooks/use-public-programmes";
import { ApiClientError, PsychHubApiClient } from "@/lib/api";
import {
  IGNORED_PROFESSIONAL_FILTERS,
  PROFESSIONAL_FILTER_CAPABILITIES,
  PROGRAMME_FILTER_CAPABILITIES,
  ProfessionalsService,
  ProgrammesService,
  PublicService,
  SUPPORTED_PROFESSIONAL_FILTERS,
  SUPPORTED_PROGRAMME_FILTERS,
  UNSUPPORTED_PROFESSIONAL_FILTERS,
  UNSUPPORTED_PROGRAMME_FILTERS,
  assertDevMockAllowed,
  isDevMockEnabled,
  mockGetPublicLessonPreview,
  mockGetPublicProfessionalDetail,
  mockGetPublicProgrammeDetail,
  mockListPublicProfessionals,
  mockListPublicProgrammes,
  mockSubmitContactEnquiry,
} from "@/services";

function jsonResponse(
  body: unknown,
  status = 200,
  headers: Record<string, string> = {},
): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: {
      "Content-Type": "application/json",
      ...headers,
    },
  });
}

afterEach(() => {
  vi.unstubAllEnvs();
});

describe("Strict staging/production dev-mock lockout", () => {
  it("blocks mocks in production, staging, or whenever NEXT_PUBLIC_ENABLE_MOCK_FALLBACKS !== 'true'", () => {
    expect(
      isDevMockEnabled({
        NODE_ENV: "production",
        NEXT_PUBLIC_APP_ENV: "development",
        NEXT_PUBLIC_ENABLE_MOCK_FALLBACKS: "true",
      }),
    ).toBe(false);

    expect(
      isDevMockEnabled({
        NODE_ENV: "development",
        NEXT_PUBLIC_APP_ENV: "staging",
        NEXT_PUBLIC_ENABLE_MOCK_FALLBACKS: "true",
      }),
    ).toBe(false);

    expect(
      isDevMockEnabled({
        NODE_ENV: "development",
        NEXT_PUBLIC_APP_ENV: "production",
        NEXT_PUBLIC_ENABLE_MOCK_FALLBACKS: "true",
      }),
    ).toBe(false);

    expect(
      isDevMockEnabled({
        NODE_ENV: "development",
        NEXT_PUBLIC_APP_ENV: "development",
        NEXT_PUBLIC_ENABLE_MOCK_FALLBACKS: "false",
      }),
    ).toBe(false);

    expect(
      isDevMockEnabled({
        NODE_ENV: "development",
        NEXT_PUBLIC_APP_ENV: "development",
        NEXT_PUBLIC_ENABLE_MOCK_FALLBACKS: "TRUE",
      }),
    ).toBe(false);

    expect(
      isDevMockEnabled({
        NODE_ENV: "development",
        NEXT_PUBLIC_APP_ENV: "development",
        NEXT_PUBLIC_ENABLE_MOCK_FALLBACKS: "true",
      }),
    ).toBe(true);
  });

  it("throws from assertDevMockAllowed and populated mock helpers when disabled", () => {
    vi.stubEnv("NODE_ENV", "production");
    vi.stubEnv("NEXT_PUBLIC_APP_ENV", "production");
    vi.stubEnv("NEXT_PUBLIC_ENABLE_MOCK_FALLBACKS", "true");

    expect(() => assertDevMockAllowed("GET /api/v1/programmes")).toThrow(
      /disabled outside development\/test/i,
    );
    expect(() => mockListPublicProfessionals()).toThrow(
      /disabled outside development\/test/i,
    );
    expect(() => mockListPublicProgrammes()).toThrow(
      /disabled outside development\/test/i,
    );
  });
});

describe("Public API Services & Live OpenAPI DTO alignment", () => {
  it("exposes honest filter capability metadata for professionals and programmes", () => {
    expect(SUPPORTED_PROFESSIONAL_FILTERS).toEqual([
      "query",
      "min_price",
      "max_price",
      "page",
      "limit",
    ]);
    expect(IGNORED_PROFESSIONAL_FILTERS).toEqual(["category", "currency"]);
    expect(UNSUPPORTED_PROFESSIONAL_FILTERS).toEqual([
      "practice_area",
      "location",
      "service",
      "sort",
    ]);
    expect(PROFESSIONAL_FILTER_CAPABILITIES.ignoredByBackend).toContain(
      "category",
    );

    expect(SUPPORTED_PROGRAMME_FILTERS).toEqual([
      "query",
      "pricing_type",
      "difficulty_level",
      "min_price",
      "max_price",
      "page",
      "limit",
    ]);
    expect(UNSUPPORTED_PROGRAMME_FILTERS).toEqual([
      "category",
      "audience",
      "age_suitability",
      "duration",
      "sort",
    ]);
    expect(PROGRAMME_FILTER_CAPABILITIES.unsupportedByBackend).toContain(
      "audience",
    );
  });

  it("aligns PublicCreatorSummaryDTO to backend profile_id and nullable professional_title", async () => {
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockResolvedValueOnce(
        jsonResponse({
          meta: {
            correlation_id: "prog-list-cid",
            timestamp: "2026-12-04T00:00:00Z",
            status_code: 200,
          },
          pagination: {
            page: 1,
            page_size: 12,
            total_items: 1,
            total_pages: 1,
            has_next: false,
            has_prev: false,
          },
          items: [
            {
              id: "30000000-0000-4000-8000-000000000001",
              slug: "stress-balance",
              title: "Stress Balance",
              summary: "Introductory guide",
              pricing_type: "free",
              price: "0.00",
              currency: "KES",
              difficulty_level: "beginner",
              publication_status: "published",
              published_at: "2026-12-01T10:00:00Z",
              modules_count: 1,
              lessons_count: 2,
              creator: {
                profile_id: "10000000-0000-4000-8000-000000000009",
                professional_title: null,
                headline: null,
              },
            },
          ],
        }),
      )
      .mockResolvedValueOnce(
        jsonResponse({
          id: "30000000-0000-4000-8000-000000000001",
          slug: "stress-balance",
          title: "Stress Balance",
          summary: "Introductory guide",
          description: "Full description",
          pricing_type: "free",
          price: "0.00",
          currency: "KES",
          difficulty_level: "beginner",
          publication_status: "published",
          published_at: "2026-12-01T10:00:00Z",
          creator: {
            profile_id: "10000000-0000-4000-8000-000000000009",
            professional_title: "Dr. Grace Mwangi",
            headline: "Clinical Psychologist",
          },
          modules: [
            {
              id: "40000000-0000-4000-8000-000000000001",
              title: "Module 1",
              description: null,
              display_order: 1,
              lessons: [
                {
                  id: "50000000-0000-4000-8000-000000000001",
                  slug: "lesson-1",
                  title: "Lesson 1",
                  content_type: "article",
                  duration_seconds: 300,
                  display_order: 1,
                  is_preview: true,
                },
              ],
            },
          ],
        }),
      );

    const client = new PsychHubApiClient({
      baseUrl: "http://localhost:8000",
      fetchImpl: fetchMock,
    });
    const service = new ProgrammesService(client);

    const listRes = await service.listPublic({
      query: "stress",
      pricing_type: "free",
      difficulty_level: "beginner",
      page: 1,
      limit: 12,
    });
    expect(listRes.items[0].creator.profile_id).toBe(
      "10000000-0000-4000-8000-000000000009",
    );
    expect(listRes.items[0].creator.professional_title).toBeNull();

    const detailRes = await service.getPublicDetail("stress-balance");
    expect(detailRes.data.creator.profile_id).toBe(
      "10000000-0000-4000-8000-000000000009",
    );
    expect(detailRes.data.modules[0].lessons[0].is_preview).toBe(true);
  });

  it("handles ProfessionalsService detail, availability services, and staging 404 on categories", async () => {
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockResolvedValueOnce(
        jsonResponse({
          id: "10000000-0000-4000-8000-000000000101",
          slug: "dr-grace",
          professional_title: "Dr. Grace",
          headline: "Clinical Psychologist",
          bio: "Experienced practitioner.",
          avatar_url: null,
          consultation_duration_minutes: 50,
          default_hourly_rate: "3500.00",
          currency: "KES",
          category_name: "Clinical Psychologist",
          active_services_count: 1,
          services: [
            {
              id: "20000000-0000-4000-8000-000000000201",
              professional_profile_id: "10000000-0000-4000-8000-000000000101",
              title: "Initial Consultation",
              description: "50-minute online consultation.",
              service_type: "individual_consultation",
              duration_minutes: 50,
              price: "3500.00",
              currency: "KES",
              is_active: true,
              created_at: "2026-12-01T00:00:00Z",
              updated_at: "2026-12-01T00:00:00Z",
            },
          ],
        }),
      )
      .mockResolvedValueOnce(
        jsonResponse({
          meta: {
            correlation_id: "svc-list-cid",
            timestamp: "2026-12-04T00:00:00Z",
            status_code: 200,
          },
          data: [
            {
              id: "20000000-0000-4000-8000-000000000201",
              professional_profile_id: "10000000-0000-4000-8000-000000000101",
              title: "Initial Consultation",
              description: "50-minute online consultation.",
              service_type: "individual_consultation",
              duration_minutes: 50,
              price: "3500.00",
              currency: "KES",
              is_active: true,
            },
          ],
        }),
      )
      .mockResolvedValueOnce(
        jsonResponse(
          {
            meta: {
              correlation_id: "cat-404-cid",
              timestamp: "2026-12-04T00:00:00Z",
              status_code: 404,
            },
            error_code: "HTTP_404",
            message: "Not Found",
          },
          404,
        ),
      );

    vi.stubEnv("NODE_ENV", "development");
    vi.stubEnv("NEXT_PUBLIC_APP_ENV", "staging");
    vi.stubEnv("NEXT_PUBLIC_ENABLE_MOCK_FALLBACKS", "true");

    const client = new PsychHubApiClient({
      baseUrl: "http://localhost:8000",
      fetchImpl: fetchMock,
    });
    const service = new ProfessionalsService(client);

    const detail = await service.getPublicDetail("dr-grace");
    expect(detail.data.services).toHaveLength(1);

    const services = await service.listServices(
      "10000000-0000-4000-8000-000000000101",
    );
    expect(services.correlationId).toBe("svc-list-cid");
    expect(services.data[0].title).toBe("Initial Consultation");

    // In staging, 404 MUST NOT fall back to mock categories
    await expect(service.listCategories()).rejects.toMatchObject({
      status: 404,
      errorCode: "HTTP_404",
      isNotFoundError: true,
    });
  });

  it("PublicService handles announcements, 401 privacy notice without crashing, and never fakes contact in staging/prod", async () => {
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockResolvedValueOnce(
        jsonResponse({
          meta: {
            correlation_id: "ann-200-cid",
            timestamp: "2026-12-04T00:00:00Z",
            status_code: 200,
          },
          data: [
            {
              id: "60000000-0000-4000-8000-000000000001",
              title: "Platform Notice",
              body: "Scheduled maintenance window.",
              announcement_type: "info",
              target_audience: "all",
              is_active: true,
              starts_at: "2026-12-01T00:00:00Z",
              ends_at: null,
              created_by_user_id: "00000000-0000-4000-8000-000000000001",
              created_at: "2026-12-01T00:00:00Z",
            },
          ],
        }),
      )
      .mockResolvedValueOnce(
        jsonResponse(
          {
            code: "UNAUTHORIZED",
            message: "Authentication required.",
          },
          401,
          { "X-Correlation-ID": "priv-401-cid" },
        ),
      )
      .mockResolvedValueOnce(
        jsonResponse(
          {
            meta: {
              correlation_id: "contact-404-live",
              timestamp: "2026-12-04T00:00:00Z",
              status_code: 404,
            },
            error_code: "HTTP_404",
            message: "Not Found",
          },
          404,
        ),
      )
      .mockResolvedValueOnce(
        jsonResponse(
          {
            meta: {
              correlation_id: "contact-404-staging",
              timestamp: "2026-12-04T00:00:00Z",
              status_code: 404,
            },
            error_code: "HTTP_404",
            message: "Not Found",
          },
          404,
        ),
      )
      .mockResolvedValueOnce(
        jsonResponse(
          {
            meta: {
              correlation_id: "contact-404-dev",
              timestamp: "2026-12-04T00:00:00Z",
              status_code: 404,
            },
            error_code: "HTTP_404",
            message: "Not Found",
          },
          404,
        ),
      );

    const client = new PsychHubApiClient({
      baseUrl: "http://localhost:8000",
      fetchImpl: fetchMock,
    });
    const publicSvc = new PublicService(client);

    const announcements = await publicSvc.listAnnouncements("all");
    expect(announcements.data).toHaveLength(1);
    expect(announcements.correlationId).toBe("ann-200-cid");

    // 401 on privacy notice must resolve cleanly with requiresAuth: true
    const privacy = await publicSvc.getActivePrivacyNotice();
    expect(privacy.status).toBe(401);
    expect(privacy.data.available).toBe(false);
    expect(privacy.data.requiresAuth).toBe(true);
    expect(privacy.data.notice).toBeNull();
    expect(privacy.correlationId).toBe("priv-401-cid");

    const enquiryPayload = {
      full_name: "Amina Wanjiku",
      email: "amina@example.com",
      category: "general" as const,
      subject: "Question about sessions",
      message: "Hello, how do online sessions work?",
    };

    // Even in dev mode, default call MUST throw real 404 (never fake submission success)
    vi.stubEnv("NODE_ENV", "development");
    vi.stubEnv("NEXT_PUBLIC_APP_ENV", "development");
    vi.stubEnv("NEXT_PUBLIC_ENABLE_MOCK_FALLBACKS", "true");
    await expect(
      publicSvc.submitContactEnquiry(enquiryPayload),
    ).rejects.toMatchObject({
      status: 404,
      correlationId: "contact-404-live",
    });

    // In staging, even passing useDevMock: true MUST throw real 404
    vi.stubEnv("NEXT_PUBLIC_APP_ENV", "staging");
    await expect(
      publicSvc.submitContactEnquiry(enquiryPayload, { useDevMock: true }),
    ).rejects.toMatchObject({
      status: 404,
      correlationId: "contact-404-staging",
    });

    // In dev mode with explicit useDevMock: true, dev-mock acknowledgement is allowed
    vi.stubEnv("NEXT_PUBLIC_APP_ENV", "development");
    const mockRes = await publicSvc.submitContactEnquiry(enquiryPayload, {
      useDevMock: true,
    });
    expect(mockRes.source).toBe("dev-mock");
    expect(mockRes.data.status).toBe("dev_mock_received");
  });

  it("normalizes 500 INTERNAL_SERVER_ERROR envelopes in services and hooks", async () => {
    const fetchMock = vi.fn<typeof fetch>().mockImplementation(async () =>
      jsonResponse(
        {
          meta: {
            correlation_id: "srv-500-cid",
            timestamp: "2026-12-04T00:00:00Z",
            status_code: 500,
          },
          error_code: "INTERNAL_SERVER_ERROR",
          message: "An unexpected internal server error occurred.",
        },
        500,
      ),
    );

    const client = new PsychHubApiClient({
      baseUrl: "http://localhost:8000",
      fetchImpl: fetchMock,
    });
    const prosService = new ProfessionalsService(client);
    const progsService = new ProgrammesService(client);

    const { result: prosHook } = renderHook(() =>
      usePublicProfessionals({ service: prosService }),
    );
    await waitFor(() => expect(prosHook.current.loading).toBe(false));
    expect(prosHook.current.error).toBeInstanceOf(ApiClientError);
    expect(prosHook.current.error?.status).toBe(500);
    expect(prosHook.current.correlationId).toBe("srv-500-cid");
    expect(prosHook.current.items).toEqual([]);

    const { result: progsHook } = renderHook(() =>
      usePublicProgrammes({ service: progsService }),
    );
    await waitFor(() => expect(progsHook.current.loading).toBe(false));
    expect(progsHook.current.error).toBeInstanceOf(ApiClientError);
    expect(progsHook.current.error?.status).toBe(500);
    expect(progsHook.current.correlationId).toBe("srv-500-cid");
  });

  it("supports isolated dev-only populated fixtures and opt-in hook preview when dev mocks enabled", async () => {
    vi.stubEnv("NODE_ENV", "development");
    vi.stubEnv("NEXT_PUBLIC_APP_ENV", "development");
    vi.stubEnv("NEXT_PUBLIC_ENABLE_MOCK_FALLBACKS", "true");

    const pros = mockListPublicProfessionals({ query: "Grace" });
    expect(pros.source).toBe("dev-mock");
    expect(pros.items).toHaveLength(1);
    expect(pros.items[0].slug).toBe("dr-grace-mwangi");

    const proDetail = mockGetPublicProfessionalDetail("dr-grace-mwangi");
    expect(proDetail?.data.services.length).toBeGreaterThan(0);

    const progs = mockListPublicProgrammes({ pricing_type: "free" });
    expect(progs.source).toBe("dev-mock");
    expect(progs.items).toHaveLength(1);
    expect(progs.items[0].creator.profile_id).toBe(
      "10000000-0000-4000-8000-000000000101",
    );

    const progDetail = mockGetPublicProgrammeDetail(
      "foundations-of-everyday-stress-balance",
    );
    expect(progDetail?.data.modules[0].lessons[0].is_preview).toBe(true);

    const preview = mockGetPublicLessonPreview(
      "foundations-of-everyday-stress-balance",
      "welcome-and-how-to-use-this-programme",
    );
    expect(preview?.data.is_preview).toBe(true);

    const contactMock = mockSubmitContactEnquiry({
      full_name: "Test User",
      email: "test@example.com",
      category: "general",
      subject: "Test",
      message: "Message",
    });
    expect(contactMock.source).toBe("dev-mock");

    // Opt-in hook dev-mock preview on 500
    const fetchMock = vi.fn<typeof fetch>().mockImplementation(async () =>
      jsonResponse(
        {
          meta: {
            correlation_id: "dev-500-cid",
            timestamp: "2026-12-04T00:00:00Z",
            status_code: 500,
          },
          error_code: "INTERNAL_SERVER_ERROR",
          message: "DB fallback",
        },
        500,
      ),
    );
    const client = new PsychHubApiClient({
      baseUrl: "http://localhost:8000",
      fetchImpl: fetchMock,
    });
    const prosService = new ProfessionalsService(client);
    const { result } = renderHook(() =>
      usePublicProfessionals({
        service: prosService,
        useDevMockOnServerError: true,
      }),
    );

    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.source).toBe("dev-mock");
    expect(result.current.items.length).toBe(3);

    await act(async () => {
      await result.current.refetch({ query: "Adolescent" });
    });
    expect(result.current.items).toHaveLength(1);
  });
});
