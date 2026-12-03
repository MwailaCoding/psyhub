import { describe, expect, it } from "vitest";
import { getEnvConfig } from "@/lib/env";
import { isDevMockEnabled } from "@/services/mocks/guard";

describe("Environment configuration & dev mock guard", () => {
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
});
