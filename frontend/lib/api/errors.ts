import type { ErrorDetail } from "@/types/api";

export interface ApiClientErrorInit {
  status: number;
  errorCode: string;
  message: string;
  correlationId: string;
  details?: ErrorDetail[];
  requestUrl?: string;
  isNetworkError?: boolean;
  isTimeoutError?: boolean;
  rawPayload?: unknown;
  cause?: unknown;
}

/**
 * Normalized frontend error class unifying all 3 FastAPI backend error shapes,
 * HTTP status errors, and transport/timeout failures.
 */
export class ApiClientError extends Error {
  readonly status: number;
  readonly errorCode: string;
  readonly correlationId: string;
  readonly details: ErrorDetail[];
  readonly requestUrl?: string;
  readonly isNetworkError: boolean;
  readonly isTimeoutError: boolean;
  readonly rawPayload?: unknown;

  constructor(init: ApiClientErrorInit) {
    super(init.message);
    this.name = "ApiClientError";
    this.status = init.status;
    this.errorCode = init.errorCode;
    this.correlationId = init.correlationId;
    this.details = init.details ?? [];
    this.requestUrl = init.requestUrl;
    this.isNetworkError = init.isNetworkError ?? false;
    this.isTimeoutError = init.isTimeoutError ?? false;
    this.rawPayload = init.rawPayload;
    if (init.cause !== undefined) {
      (this as Error & { cause?: unknown }).cause = init.cause;
    }
  }

  get isAuthError(): boolean {
    return this.status === 401;
  }

  get isForbiddenError(): boolean {
    return this.status === 403;
  }

  get isValidationError(): boolean {
    return this.status === 422 || this.errorCode === "VALIDATION_ERROR";
  }

  get isNotFoundError(): boolean {
    return this.status === 404;
  }

  get isServerError(): boolean {
    return this.status >= 500;
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function extractDetails(payload: Record<string, unknown>): ErrorDetail[] {
  const rawDetails = payload.details;
  if (!Array.isArray(rawDetails)) {
    return [];
  }
  return rawDetails
    .filter((item): item is Record<string, unknown> => isRecord(item))
    .map((item) => ({
      field: typeof item.field === "string" ? item.field : null,
      message:
        typeof item.message === "string" ? item.message : "Validation error",
      code: typeof item.code === "string" ? item.code : "validation_error",
      context: isRecord(item.context) ? item.context : null,
    }));
}

/**
 * Normalize all 3 FastAPI backend error shapes documented in PH-IMPL-003:
 * 1. Canonical ErrorResponse: { meta, error_code, message, details, code? }
 * 2. PsychHubAPIException / DomainException: { code, error_code, message, details?, ... }
 * 3. Dict-detail HTTPException (auth dependencies): { code, message } or { detail }
 */
export function normalizeBackendError(args: {
  status: number;
  payload: unknown;
  fallbackCorrelationId: string;
  responseHeaders?: Headers;
  requestUrl?: string;
}): ApiClientError {
  const { status, payload, fallbackCorrelationId, responseHeaders, requestUrl } =
    args;

  let correlationId =
    responseHeaders?.get("X-Correlation-ID") ||
    responseHeaders?.get("X-Request-ID") ||
    fallbackCorrelationId;

  if (isRecord(payload)) {
    if (isRecord(payload.meta) && typeof payload.meta.correlation_id === "string") {
      correlationId = payload.meta.correlation_id;
    }

    const errorCode =
      (typeof payload.error_code === "string" && payload.error_code) ||
      (typeof payload.code === "string" && payload.code) ||
      `HTTP_${status}`;

    const message =
      (typeof payload.message === "string" && payload.message) ||
      (typeof payload.detail === "string" && payload.detail) ||
      `Request failed with status ${status}.`;

    return new ApiClientError({
      status,
      errorCode,
      message,
      correlationId,
      details: extractDetails(payload),
      requestUrl,
      rawPayload: payload,
    });
  }

  return new ApiClientError({
    status,
    errorCode: `HTTP_${status}`,
    message:
      typeof payload === "string" && payload.trim().length > 0
        ? payload
        : `Request failed with status ${status}.`,
    correlationId,
    requestUrl,
    rawPayload: payload,
  });
}
