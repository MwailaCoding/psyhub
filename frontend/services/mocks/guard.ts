import { getEnvConfig } from "@/lib/env";

/**
 * Guard ensuring development-only mock adapters are NEVER active in staging or production.
 */
export function isDevMockEnabled(
  envSource?: Record<string, string | undefined>,
): boolean {
  const config = getEnvConfig(envSource);
  return (
    config.enableMockFallbacks &&
    !config.isProduction &&
    config.appEnv !== "staging"
  );
}

export function assertDevMockAllowed(endpointName: string): void {
  if (!isDevMockEnabled()) {
    throw new Error(
      `Development mock adapter for "${endpointName}" is disabled outside development/test environments.`,
    );
  }
}
