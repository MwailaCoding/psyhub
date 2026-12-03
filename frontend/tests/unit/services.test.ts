import { describe, expect, it, vi } from "vitest";
import { PsychHubApiClient } from "@/lib/api";
import { HealthService } from "@/services/health.service";
import { ProfessionalsService } from "@/services/professionals.service";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("Service Boundaries", () => {
  it("HealthService probes live and ready endpoints", async () => {
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockResolvedValueOnce(jsonResponse({ status: "alive" }))
      .mockResolvedValueOnce(
        jsonResponse({ status: "ready", checks: { database: "ok" } }),
      );

    const client = new PsychHubApiClient({
      baseUrl: "http://localhost:8000",
      fetchImpl: fetchMock,
    });
    const health = new HealthService(client);

    const live = await health.getLive();
    const ready = await health.getReady();
    expect(live.data.status).toBe("alive");
    expect(ready.data.checks.database).toBe("ok");
  });

  it("ProfessionalsService falls back to dev mock only on 404 in dev/test", async () => {
    const fetchMock = vi.fn<typeof fetch>().mockResolvedValue(
      jsonResponse(
        {
          meta: {
            correlation_id: "c-404",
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
    vi.stubEnv("NEXT_PUBLIC_APP_ENV", "development");
    vi.stubEnv("NEXT_PUBLIC_ENABLE_MOCK_FALLBACKS", "true");

    const client = new PsychHubApiClient({
      baseUrl: "http://localhost:8000",
      fetchImpl: fetchMock,
    });
    const service = new ProfessionalsService(client);
    const categories = await service.listCategories();

    expect(categories.source).toBe("dev-mock");
    expect(categories.data.length).toBeGreaterThanOrEqual(5);

    vi.unstubAllEnvs();
  });
});
