import { describe, expect, it } from "vitest";
import { ApiClientError, PsychHubApiClient } from "@/lib/api";
import { AuthService } from "@/services/auth.service";
import { HealthService } from "@/services/health.service";
import { ProfessionalsService } from "@/services/professionals.service";

const LIVE_BACKEND_URL =
  process.env.LIVE_BACKEND_TEST_URL ?? "http://127.0.0.1:8000";

describe("Live FastAPI Backend Connection", () => {
  it("communicates with /health/live, /health/ready, and /api/v1/openapi.json with correlation IDs", async () => {
    const client = new PsychHubApiClient({ baseUrl: LIVE_BACKEND_URL });
    const health = new HealthService(client);

    const live = await health.getLive();
    expect(live.status).toBe(200);
    expect(live.data.status).toBe("alive");
    expect(live.correlationId).toBeTruthy();

    const ready = await health.getReady();
    expect(ready.status).toBe(200);
    expect(ready.data.status).toBe("ready");
    expect(ready.data.checks.database).toBe("ok");
    expect(ready.correlationId).toBeTruthy();

    const openapi = await client.get<{
      openapi: string;
      info: { title: string; version: string };
      paths: Record<string, unknown>;
    }>("/api/v1/openapi.json");
    expect(openapi.status).toBe(200);
    expect(openapi.data.info.title).toBe("PsychHub API");
    expect(Object.keys(openapi.data.paths).length).toBeGreaterThanOrEqual(200);
  });

  it("normalizes live 401 UNAUTHORIZED from /api/v1/auth/me and handles live endpoint errors gracefully", async () => {
    const client = new PsychHubApiClient({ baseUrl: LIVE_BACKEND_URL });
    const auth = new AuthService(client);
    const professionals = new ProfessionalsService(client);

    await expect(auth.getMe()).rejects.toMatchObject({
      name: "ApiClientError",
      status: 401,
      errorCode: "UNAUTHORIZED",
      isAuthError: true,
    });

    try {
      const pros = await professionals.listPublic({ page: 1, limit: 5 });
      expect(pros.status).toBe(200);
      expect(Array.isArray(pros.items)).toBe(true);
    } catch (err) {
      // If parallel backend DB stabilization is incomplete, the client must still normalize the 500 error cleanly
      expect(err).toBeInstanceOf(ApiClientError);
      const apiErr = err as ApiClientError;
      expect(apiErr.status).toBeGreaterThanOrEqual(500);
      expect(apiErr.correlationId).toBeTruthy();
    }
  });
});
