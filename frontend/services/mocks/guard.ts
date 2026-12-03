import { getEnvConfig } from "@/lib/env";

/**
 * Guard ensuring development-only mock adapters are NEVER active in staging or production.
 *
 * Strictly blocks mocks whenever:
 * - NODE_ENV === "production"
 * - NEXT_PUBLIC_APP_ENV === "staging"
 * - NEXT_PUBLIC_APP_ENV === "production"
 * - NEXT_PUBLIC_ENABLE_MOCK_FALLBACKS !== "true"
 */
export function isDevMockEnabled(
  envSource?: Record<string, string | undefined>,
): boolean {
  const rawNodeEnv = envSource ? envSource.NODE_ENV : process.env.NODE_ENV;
  const rawAppEnv = envSource
    ? envSource.NEXT_PUBLIC_APP_ENV
    : process.env.NEXT_PUBLIC_APP_ENV;
  const rawMockFlag = envSource
    ? envSource.NEXT_PUBLIC_ENABLE_MOCK_FALLBACKS
    : process.env.NEXT_PUBLIC_ENABLE_MOCK_FALLBACKS;

  const nodeEnv = (rawNodeEnv ?? "").trim().toLowerCase();
  const appEnv = (rawAppEnv ?? "").trim().toLowerCase();

  if (
    nodeEnv === "production" ||
    appEnv === "staging" ||
    appEnv === "production" ||
    rawMockFlag !== "true"
  ) {
    return false;
  }

  const config = getEnvConfig(envSource);
  return (
    config.enableMockFallbacks &&
    !config.isProduction &&
    config.appEnv !== "staging"
  );
}

export function assertDevMockAllowed(
  endpointName: string,
  envSource?: Record<string, string | undefined>,
): void {
  if (!isDevMockEnabled(envSource)) {
    throw new Error(
      `Development mock adapter for "${endpointName}" is disabled outside development/test environments.`,
    );
  }
}
