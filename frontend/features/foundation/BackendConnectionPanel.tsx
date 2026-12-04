"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Activity, RefreshCw, Server } from "lucide-react";
import { Grid } from "@/components/layout/Grid";
import { Stack } from "@/components/layout/Stack";
import { Alert } from "@/components/ui/Alert";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/Card";
import { ErrorState } from "@/components/ui/ErrorState";
import { Spinner } from "@/components/ui/Loading";
import { Text } from "@/components/ui/Typography";
import { ApiClientError } from "@/lib/api";
import { env } from "@/lib/env";
import {
  authService,
  healthService,
  isDevMockEnabled,
  professionalsService,
  programmesService,
} from "@/services";
import type {
  HealthLiveResponse,
  HealthReadyResponse,
  ProfessionalCategoryDTO,
} from "@/types/domain";

interface EndpointProbeState<T> {
  ok: boolean;
  data?: T;
  error?: ApiClientError;
  correlationId?: string;
}

interface ProbeSnapshot {
  live?: EndpointProbeState<HealthLiveResponse>;
  ready?: EndpointProbeState<HealthReadyResponse>;
  authMe?: EndpointProbeState<{ authenticated: boolean }>;
  professionals?: EndpointProbeState<{ totalItems: number }>;
  programmes?: EndpointProbeState<{ totalItems: number }>;
  categories?: ProfessionalCategoryDTO[];
  categoriesSource?: "live" | "dev-mock" | "preview";
}

function toApiError(err: unknown): ApiClientError {
  if (err instanceof ApiClientError) {
    return err;
  }
  return new ApiClientError({
    status: 0,
    errorCode: "DIAGNOSTIC_ERROR",
    message: err instanceof Error ? err.message : "Failed to reach backend API.",
    correlationId: "client-probe",
    isNetworkError: true,
  });
}

export function BackendConnectionPanel() {
  const [loading, setLoading] = useState(true);
  const [snapshot, setSnapshot] = useState<ProbeSnapshot>({});

  const runDiagnostics = useCallback(async () => {
    setLoading(true);

    const [liveRes, readyRes, authRes, prosRes, progsRes, catRes] =
      await Promise.allSettled([
        healthService.getLive(),
        healthService.getReady(),
        authService.getMe(),
        professionalsService.listPublic({ page: 1, limit: 5 }),
        programmesService.listPublic({ page: 1, limit: 5 }),
        professionalsService.listCategories(),
      ]);

    setSnapshot({
      live:
        liveRes.status === "fulfilled"
          ? {
              ok: true,
              data: liveRes.value.data,
              correlationId: liveRes.value.correlationId,
            }
          : { ok: false, error: toApiError(liveRes.reason) },
      ready:
        readyRes.status === "fulfilled"
          ? {
              ok: true,
              data: readyRes.value.data,
              correlationId: readyRes.value.correlationId,
            }
          : { ok: false, error: toApiError(readyRes.reason) },
      authMe:
        authRes.status === "fulfilled"
          ? {
              ok: true,
              data: { authenticated: true },
              correlationId: authRes.value.correlationId,
            }
          : { ok: false, error: toApiError(authRes.reason) },
      professionals:
        prosRes.status === "fulfilled"
          ? {
              ok: true,
              data: { totalItems: prosRes.value.pagination.total_items },
              correlationId: prosRes.value.correlationId,
            }
          : { ok: false, error: toApiError(prosRes.reason) },
      programmes:
        progsRes.status === "fulfilled"
          ? {
              ok: true,
              data: { totalItems: progsRes.value.pagination.total_items },
              correlationId: progsRes.value.correlationId,
            }
          : { ok: false, error: toApiError(progsRes.reason) },
      categories:
        catRes.status === "fulfilled" ? catRes.value.data : undefined,
      categoriesSource:
        catRes.status === "fulfilled" ? catRes.value.source : undefined,
    });

    setLoading(false);
  }, []);

  useEffect(() => {
    void runDiagnostics();
  }, [runDiagnostics]);

  return (
    <Card surface="white" padding="lg" id="backend">
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <Server
              className="h-5 w-5 text-[var(--ph-color-slate-blue)]"
              aria-hidden="true"
            />
            <CardTitle>FastAPI Backend Connection &amp; Telemetry Probe</CardTitle>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant={env.isProduction ? "navy" : "info"}>
              ENV: {env.appEnv}
            </Badge>
            <Badge variant={isDevMockEnabled() ? "warning" : "neutral"}>
              Dev Mocks: {isDevMockEnabled() ? "Enabled (Dev Only)" : "Disabled"}
            </Badge>
            <Button
              size="sm"
              variant="outline"
              onClick={() => void runDiagnostics()}
              loading={loading}
              leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
            >
              Re-verify
            </Button>
          </div>
        </div>
        <CardDescription>
          Target API Base URL: <code className="font-mono">{env.apiBaseUrl}</code> • Session
          transport: <code>credentials: &quot;include&quot;</code> (zero Web Storage tokens).
        </CardDescription>
      </CardHeader>

      <CardContent>
        {loading && !snapshot.live ? (
          <div className="flex items-center gap-3 py-6">
            <Spinner />
            <Text variant="supporting" tone="secondary">
              Probing FastAPI health endpoints and OpenAPI-typed services...
            </Text>
          </div>
        ) : (
          <Stack gap="4">
            <Grid cols={4} gap="4">
              <div className="rounded-[var(--ph-radius-md)] border border-[var(--ph-color-border)] bg-[var(--ph-color-pearl)] p-4">
                <Text variant="caption" tone="secondary">
                  GET /health/live
                </Text>
                {snapshot.live?.ok ? (
                  <>
                    <div className="mt-1 flex items-center gap-2">
                      <Activity className="h-4 w-4 text-[var(--ph-ui-success-text)]" />
                      <span className="font-semibold text-[var(--ph-color-midnight-navy)]">
                        {snapshot.live.data?.status}
                      </span>
                    </div>
                    <Text variant="caption" tone="secondary" className="mt-2 truncate font-mono">
                      CID: {snapshot.live.correlationId}
                    </Text>
                  </>
                ) : (
                  <Text variant="caption" className="mt-1 text-[var(--ph-ui-error-text)]">
                    {snapshot.live?.error?.errorCode ?? "UNREACHABLE"}
                  </Text>
                )}
              </div>

              <div className="rounded-[var(--ph-radius-md)] border border-[var(--ph-color-border)] bg-[var(--ph-color-pearl)] p-4">
                <Text variant="caption" tone="secondary">
                  GET /health/ready
                </Text>
                {snapshot.ready?.ok ? (
                  <>
                    <div className="mt-1 flex items-center gap-2">
                      <Badge
                        variant={
                          snapshot.ready.data?.status === "ready" ? "success" : "warning"
                        }
                      >
                        {snapshot.ready.data?.status}
                      </Badge>
                      <span className="text-xs text-[var(--ph-color-text-secondary)]">
                        DB: {snapshot.ready.data?.checks?.database ?? "n/a"}
                      </span>
                    </div>
                    <Text variant="caption" tone="secondary" className="mt-2 truncate font-mono">
                      CID: {snapshot.ready.correlationId}
                    </Text>
                  </>
                ) : (
                  <Text variant="caption" className="mt-1 text-[var(--ph-ui-error-text)]">
                    {snapshot.ready?.error?.errorCode ?? "UNREADY"}
                  </Text>
                )}
              </div>

              <div className="rounded-[var(--ph-radius-md)] border border-[var(--ph-color-border)] bg-[var(--ph-color-pearl)] p-4">
                <Text variant="caption" tone="secondary">
                  GET /api/v1/auth/me (Cookie Check)
                </Text>
                <div className="mt-1 flex items-center gap-2">
                  <Badge variant={snapshot.authMe?.ok ? "success" : "info"}>
                    {snapshot.authMe?.ok
                      ? "Authenticated"
                      : `${snapshot.authMe?.error?.status ?? 0} ${snapshot.authMe?.error?.errorCode ?? ""}`}
                  </Badge>
                </div>
                <Text variant="caption" tone="secondary" className="mt-2 truncate font-mono">
                  CID:{" "}
                  {snapshot.authMe?.correlationId ??
                    snapshot.authMe?.error?.correlationId}
                </Text>
              </div>

              <div className="rounded-[var(--ph-radius-md)] border border-[var(--ph-color-border)] bg-[var(--ph-color-pearl)] p-4">
                <Text variant="caption" tone="secondary">
                  GET /api/v1/public/professionals
                </Text>
                {snapshot.professionals?.ok ? (
                  <p className="mt-1 text-lg font-bold text-[var(--ph-color-midnight-navy)]">
                    {snapshot.professionals.data?.totalItems ?? 0} records
                  </p>
                ) : (
                  <div className="mt-1">
                    <Badge variant="warning">
                      {snapshot.professionals?.error?.status}{" "}
                      {snapshot.professionals?.error?.errorCode}
                    </Badge>
                    <Text variant="caption" tone="secondary" className="mt-1 truncate font-mono">
                      CID: {snapshot.professionals?.error?.correlationId}
                    </Text>
                  </div>
                )}
              </div>
            </Grid>

            {snapshot.professionals && !snapshot.professionals.ok && snapshot.professionals.error && (
              <ErrorState
                title="Public Catalogue Backend Stabilization Notice"
                message={`${snapshot.professionals.error.message} (Backend DB schema/auth stabilization is running in parallel; API client normalized the FastAPI error envelope and correlation ID.)`}
                errorCode={snapshot.professionals.error.errorCode}
                correlationId={snapshot.professionals.error.correlationId}
                onRetry={() => void runDiagnostics()}
              />
            )}

            {snapshot.categories && (
              <Alert
                variant="info"
                title={`Categories Endpoint Adapter (${snapshot.categoriesSource})`}
              >
                <code>GET /api/v1/professionals/categories</code> is not mounted in FastAPI yet
                (PH-IMPL-003). Dev-only mock adapter returned {snapshot.categories.length} seeded
                category definitions ({snapshot.categories.map((c) => c.name).join(", ")}).
              </Alert>
            )}
          </Stack>
        )}
      </CardContent>
    </Card>
  );
}
