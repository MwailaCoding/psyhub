/**
 * Typed Frontend Environment Configuration
 *
 * Uses static `process.env.NEXT_PUBLIC_*` property accesses in the default branch
 * so Next.js Turbopack/Webpack inlines identical values on both SSR and Browser
 * bundles (preventing hydration mismatches).
 */

export type FrontendAppEnv = "development" | "test" | "staging" | "production";

export interface FrontendEnvConfig {
  readonly apiBaseUrl: string;
  readonly appEnv: FrontendAppEnv;
  readonly enableMockFallbacks: boolean;
  readonly publicPreviewMode: boolean;
  readonly apiTimeoutMs: number;
  readonly isProduction: boolean;
  readonly isDevelopment: boolean;
}

function normalizeUrl(raw: string | undefined, fallback: string): string {
  const value = (raw ?? fallback).trim();
  if (value === "/") return "";
  return value.replace(/\/+$/, "");
}

function parseAppEnv(raw: string | undefined): FrontendAppEnv {
  const normalized = (raw ?? "development").trim().toLowerCase();
  if (
    normalized === "development" ||
    normalized === "test" ||
    normalized === "staging" ||
    normalized === "production"
  ) {
    return normalized;
  }
  return "development";
}

function parseTimeoutMs(raw: string | undefined): number {
  const parsed = Number(raw ?? "15000");
  if (!Number.isFinite(parsed) || parsed < 1000 || parsed > 120000) {
    return 15000;
  }
  return Math.floor(parsed);
}

export function getEnvConfig(
  envSource?: Record<string, string | undefined>,
): FrontendEnvConfig {
  const rawNodeEnv = envSource ? envSource.NODE_ENV : process.env.NODE_ENV;
  const rawAppEnv = envSource
    ? envSource.NEXT_PUBLIC_APP_ENV
    : process.env.NEXT_PUBLIC_APP_ENV;
  const rawApiBaseUrl = envSource
    ? envSource.NEXT_PUBLIC_API_BASE_URL
    : process.env.NEXT_PUBLIC_API_BASE_URL;
  const rawMockFlag = envSource
    ? envSource.NEXT_PUBLIC_ENABLE_MOCK_FALLBACKS
    : process.env.NEXT_PUBLIC_ENABLE_MOCK_FALLBACKS;
  const rawPreviewFlag = envSource
    ? envSource.NEXT_PUBLIC_PUBLIC_PREVIEW_MODE
    : process.env.NEXT_PUBLIC_PUBLIC_PREVIEW_MODE;
  const rawTimeout = envSource
    ? envSource.NEXT_PUBLIC_API_TIMEOUT_MS
    : process.env.NEXT_PUBLIC_API_TIMEOUT_MS;

  const nodeEnv = (rawNodeEnv ?? "development").toLowerCase();
  const appEnv = parseAppEnv(rawAppEnv);
  const isProduction = nodeEnv === "production" || appEnv === "production";
  const isDevelopment = appEnv === "development" && !isProduction;

  // Mock fallbacks are strictly prohibited in production or staging builds.
  const mockRequested = (rawMockFlag ?? "false").toLowerCase() === "true";
  const enableMockFallbacks =
    !isProduction && appEnv !== "staging" && mockRequested;
  const publicPreviewMode =
    (rawPreviewFlag ?? "false").trim().toLowerCase() === "true";

  return {
    apiBaseUrl: normalizeUrl(rawApiBaseUrl, "/api/backend"),
    appEnv,
    enableMockFallbacks,
    publicPreviewMode,
    apiTimeoutMs: parseTimeoutMs(rawTimeout),
    isProduction,
    isDevelopment,
  };
}

export const env = getEnvConfig();
