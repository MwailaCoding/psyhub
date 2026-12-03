import type {
  ApiResult,
  PaginatedApiResult,
  PaginatedResponse,
  PaginationMeta,
  ResponseMeta,
  StandardResponse,
} from "@/types/api";

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isResponseMeta(value: unknown): value is ResponseMeta {
  return (
    isRecord(value) &&
    typeof value.correlation_id === "string" &&
    typeof value.status_code === "number"
  );
}

function isPaginationMeta(value: unknown): value is PaginationMeta {
  return (
    isRecord(value) &&
    typeof value.page === "number" &&
    typeof value.page_size === "number" &&
    typeof value.total_items === "number" &&
    typeof value.total_pages === "number"
  );
}

export function isStandardEnvelope<T>(
  payload: unknown,
): payload is StandardResponse<T> {
  return (
    isRecord(payload) &&
    isResponseMeta(payload.meta) &&
    "data" in payload
  );
}

export function isPaginatedEnvelope<T>(
  payload: unknown,
): payload is PaginatedResponse<T> {
  return (
    isRecord(payload) &&
    isResponseMeta(payload.meta) &&
    isPaginationMeta(payload.pagination) &&
    Array.isArray(payload.items)
  );
}

/**
 * Parse either a wrapped StandardResponse<T> envelope (engagements, bookings,
 * payments, finance, communication, administration) or a raw DTO/list
 * (identity, professionals, marketplace, /health/*) into a uniform ApiResult<T>.
 */
export function parseSingleResponse<T>(args: {
  payload: unknown;
  status: number;
  headerCorrelationId: string;
}): ApiResult<T> {
  const { payload, status, headerCorrelationId } = args;

  if (isStandardEnvelope<T>(payload)) {
    return {
      data: payload.data,
      status,
      correlationId: payload.meta.correlation_id || headerCorrelationId,
      meta: payload.meta,
      source: "live",
    };
  }

  const meta =
    isRecord(payload) && isResponseMeta(payload.meta) ? payload.meta : undefined;

  return {
    data: payload as T,
    status,
    correlationId: meta?.correlation_id || headerCorrelationId,
    meta,
    source: "live",
  };
}

/**
 * Parse a PaginatedResponse<T> envelope into PaginatedApiResult<T>.
 * Also gracefully wraps a raw array fallback if an unpaginated list is returned.
 */
export function parsePaginatedResponse<T>(args: {
  payload: unknown;
  status: number;
  headerCorrelationId: string;
}): PaginatedApiResult<T> {
  const { payload, status, headerCorrelationId } = args;

  if (isPaginatedEnvelope<T>(payload)) {
    return {
      items: payload.items,
      pagination: payload.pagination,
      status,
      correlationId: payload.meta.correlation_id || headerCorrelationId,
      meta: payload.meta,
      source: "live",
    };
  }

  const items = Array.isArray(payload) ? (payload as T[]) : [];
  return {
    items,
    pagination: {
      page: 1,
      page_size: items.length || 20,
      total_items: items.length,
      total_pages: items.length > 0 ? 1 : 0,
      has_next: false,
      has_prev: false,
    },
    status,
    correlationId: headerCorrelationId,
    source: "live",
  };
}
