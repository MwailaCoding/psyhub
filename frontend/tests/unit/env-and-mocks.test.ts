import { afterEach, describe, expect, it, vi } from "vitest";
import { getEnvConfig } from "@/lib/env";
import {
  assertDevMockAllowed,
  assertPublicShowcaseAllowed,
  isDevMockEnabled,
  isPublicPreviewEnabled,
  resolveShowcaseSource,
} from "@/services";

describe("Environment configuration & dev mock guard", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
  });

  it("normalizes trailing slashes on API base URL", () => {
    const cfg = getEnvConfig({
      NODE_ENV: "development",
      NEXT_PUBLIC_API_BASE_URL: "http://localhost:8000///",
      NEXT_PUBLIC_APP_ENV: "development",
      NEXT_PUBLIC_ENABLE_MOCK_FALLBACKS: "true",
    });

    expect(cfg.apiBaseUrl).toBe("http://localhost:8000");
    expect(cfg.enableMockFallbacks).toBe(true);
    expect(cfg.isDevelopment).toBe(true);
    expect(cfg.isProduction).toBe(false);
  });

  it("forces dev mock adapters OFF in production and staging regardless of env flag", () => {
    expect(
      isDevMockEnabled({
        NODE_ENV: "production",
        NEXT_PUBLIC_APP_ENV: "production",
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
        NEXT_PUBLIC_APP_ENV: "development",
        NEXT_PUBLIC_ENABLE_MOCK_FALLBACKS: "true",
      }),
    ).toBe(true);
  });

  it("allows standalone public preview showcase only when NEXT_PUBLIC_PUBLIC_PREVIEW_MODE is true", () => {
    expect(
      isPublicPreviewEnabled({
        NODE_ENV: "production",
        NEXT_PUBLIC_PUBLIC_PREVIEW_MODE: "false",
      }),
    ).toBe(false);

    expect(
      isPublicPreviewEnabled({
        NODE_ENV: "production",
        NEXT_PUBLIC_PUBLIC_PREVIEW_MODE: "true",
      }),
    ).toBe(true);

    expect(
      resolveShowcaseSource({
        NODE_ENV: "production",
        NEXT_PUBLIC_PUBLIC_PREVIEW_MODE: "true",
      }),
    ).toBe("preview");

    // Public showcase guard passes cleanly for standalone client builds
    expect(() =>
      assertPublicShowcaseAllowed("GET /api/v1/public/professionals", {
        NODE_ENV: "production",
        NEXT_PUBLIC_PUBLIC_PREVIEW_MODE: "true",
      }),
    ).not.toThrow();

    // Admin/internal dev mock guard remains strictly blocked in production preview mode
    expect(() =>
      assertDevMockAllowed("GET /api/v1/administration/dashboard/kpis", {
        NODE_ENV: "production",
        NEXT_PUBLIC_PUBLIC_PREVIEW_MODE: "true",
        NEXT_PUBLIC_ENABLE_MOCK_FALLBACKS: "true",
      }),
    ).toThrow();
  });
});
