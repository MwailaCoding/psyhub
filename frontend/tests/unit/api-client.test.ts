import { describe, expect, it, vi } from "vitest";
import { ApiClientError, PsychHubApiClient } from "@/lib/api";
import { AuthService } from "@/services/auth.service";

function jsonResponse(
  body: unknown,
  status = 200,
  headers: Record<string, string> = {},
): Response {
  return new Response(
    body === undefined ? null : JSON.stringify(body),
    {
      status,
      headers: {
        "Content-Type": "application/json",
        ...headers,
      },
    },
  );
}

describe("PsychHubApiClient", () => {
  it("always sends credentials: include and correlation ID headers", async () => {
    const fetchMock = vi.fn<typeof fetch>().mockResolvedValue(
      jsonResponse(
        { status: "alive" },
        200,
        { "X-Correlation-ID": "srv-corr-123" },
      ),
    );

    const client = new PsychHubApiClient({
      baseUrl: "http://localhost:8000",
      fetchImpl: fetchMock,
    });

    const result = await client.get<{ status: string }>("/health/live");

    expect(result.data).toEqual({ status: "alive" });
    expect(result.correlationId).toBe("srv-corr-123");
    expect(fetchMock).toHaveBeenCalledTimes(1);

    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("http://localhost:8000/health/live");
    expect(init?.credentials).toBe("include");
    const sentHeaders = init?.headers as Headers;
    expect(sentHeaders.get("X-Correlation-ID")).toBeTruthy();
    expect(sentHeaders.get("X-Request-ID")).toBe(
      sentHeaders.get("X-Correlation-ID"),
    );
  });

  it("unwraps StandardResponse<T> and PaginatedResponse<T> envelopes cleanly", async () => {
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockResolvedValueOnce(
        jsonResponse({
          meta: {
            correlation_id: "c-std-1",
            timestamp: "2026-12-04T00:00:00Z",
            status_code: 200,
          },
          data: { id: "abc", title: "Session" },
        }),
      )
      .mockResolvedValueOnce(
        jsonResponse({
          meta: {
            correlation_id: "c-pag-2",
            timestamp: "2026-12-04T00:00:00Z",
            status_code: 200,
          },
          pagination: {
            page: 1,
            page_size: 10,
            total_items: 1,
            total_pages: 1,
            has_next: false,
            has_prev: false,
          },
          items: [{ id: "p-1" }],
        }),
      );

    const client = new PsychHubApiClient({
      baseUrl: "http://localhost:8000",
      fetchImpl: fetchMock,
    });

    const single = await client.get<{ id: string; title: string }>("/api/v1/test");
    expect(single.data).toEqual({ id: "abc", title: "Session" });
    expect(single.correlationId).toBe("c-std-1");

    const paged = await client.getPaginated<{ id: string }>("/api/v1/test-list");
    expect(paged.items).toEqual([{ id: "p-1" }]);
    expect(paged.pagination.total_items).toBe(1);
    expect(paged.correlationId).toBe("c-pag-2");
  });

  it("normalizes all 3 FastAPI error shapes into ApiClientError", async () => {
    const fetchMock = vi
      .fn<typeof fetch>()
      // Shape 1: Canonical ErrorResponse (422 validation)
      .mockResolvedValueOnce(
        jsonResponse(
          {
            meta: {
              correlation_id: "err-422-cid",
              timestamp: "2026-12-04T00:00:00Z",
              status_code: 422,
            },
            error_code: "VALIDATION_ERROR",
            message: "Request input validation failed.",
            details: [
              {
                field: "body -> email",
                message: "value is not a valid email address",
                code: "value_error",
              },
            ],
          },
          422,
        ),
      )
      // Shape 2: DomainException / PsychHubAPIException (no meta)
      .mockResolvedValueOnce(
        jsonResponse(
          {
            code: "SLOT_ALREADY_RESERVED",
            error_code: "SLOT_ALREADY_RESERVED",
            message: "Selected slot is already held.",
          },
          409,
          { "X-Correlation-ID": "err-409-cid" },
        ),
      )
      // Shape 3: Auth dict-detail HTTPException (401)
      .mockResolvedValueOnce(
        jsonResponse(
          {
            code: "UNAUTHORIZED",
            message: "Authentication credentials were not provided.",
          },
          401,
          { "X-Correlation-ID": "err-401-cid" },
        ),
      );

    const onUnauthorized = vi.fn();
    const client = new PsychHubApiClient({
      baseUrl: "http://localhost:8000",
      fetchImpl: fetchMock,
      onUnauthorized,
    });

    await expect(client.post("/api/v1/auth/register", {})).rejects.toMatchObject({
      name: "ApiClientError",
      status: 422,
      errorCode: "VALIDATION_ERROR",
      correlationId: "err-422-cid",
      isValidationError: true,
    });

    await expect(client.post("/api/v1/bookings/reserve", {})).rejects.toMatchObject({
      status: 409,
      errorCode: "SLOT_ALREADY_RESERVED",
      correlationId: "err-409-cid",
    });

    await expect(client.get("/api/v1/auth/me")).rejects.toBeInstanceOf(
      ApiClientError,
    );
    expect(onUnauthorized).toHaveBeenCalledTimes(1);
  });

  it("handles 204 No Content and never touches localStorage or sessionStorage on login", async () => {
    const localSetSpy = vi.spyOn(Storage.prototype, "setItem");
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockResolvedValueOnce(new Response(null, { status: 204 }))
      .mockResolvedValueOnce(
        jsonResponse({
          user_id: "u-1",
          email: "user@example.com",
          roles: ["client"],
          account_status: "active",
          session_token: "opaque-token-must-not-be-persisted-in-web-storage",
        }),
      );

    const client = new PsychHubApiClient({
      baseUrl: "http://localhost:8000",
      fetchImpl: fetchMock,
    });

    const del = await client.delete("/api/v1/author/programmes/1");
    expect(del.status).toBe(204);
    expect(del.data).toBeUndefined();

    const auth = new AuthService(client);
    await auth.login({ email: "user@example.com", password: "Password123!" });

    expect(localSetSpy).not.toHaveBeenCalled();
    localSetSpy.mockRestore();
  });
});
