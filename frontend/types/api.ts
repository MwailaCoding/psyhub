/**
 * Canonical PsychHub Backend API Envelope & Error Types
 *
 * Derived directly from live FastAPI OpenAPI schema (/api/v1/openapi.json)
 * and backend/app/core/contracts/v1/api.py + backend/app/api/middleware/error_handler.py.
 */

export interface ResponseMeta {
  correlation_id: string;
  timestamp: string;
  status_code: number;
  request_id?: string | null;
}

export interface StandardResponse<T> {
  meta: ResponseMeta;
  data: T;
}

export interface PaginationMeta {
  page: number;
  page_size: number;
  total_items: number;
  total_pages: number;
  has_next: boolean;
  has_prev: boolean;
}

export interface PaginatedResponse<T> {
  meta: ResponseMeta;
  pagination: PaginationMeta;
  items: T[];
}

export interface CursorMeta {
  next_cursor?: string | null;
  prev_cursor?: string | null;
  has_more: boolean;
  total_items?: number | null;
}

export interface CursorPaginatedResponse<T> {
  meta: ResponseMeta;
  cursor: CursorMeta;
  items: T[];
}

export interface ActionResponse {
  meta: ResponseMeta;
  success: boolean;
  message: string;
  resource_id?: string | null;
}

export interface EmptyResponse {
  meta: ResponseMeta;
  success: boolean;
}

export interface ErrorDetail {
  field?: string | null;
  message: string;
  code: string;
  context?: Record<string, unknown> | null;
}

/**
 * Shape 1: Canonical RFC 7807 ErrorResponse (validation errors & string HTTPExceptions)
 */
export interface BackendErrorResponseEnvelope {
  meta: ResponseMeta;
  error_code: string;
  message: string;
  details?: ErrorDetail[];
  code?: string | null;
  error_uri?: string | null;
}

/**
 * Shape 2: PsychHubAPIException / DomainException payload (no meta wrapper)
 */
export interface BackendDomainExceptionPayload {
  code: string;
  error_code: string;
  message: string;
  details?: ErrorDetail[];
  [extra: string]: unknown;
}

/**
 * Shape 3: Auth dependency dict-detail HTTPException payload
 */
export interface BackendDictDetailErrorPayload {
  code?: string;
  message?: string;
  detail?: string;
  [extra: string]: unknown;
}

export interface ApiResult<T> {
  data: T;
  status: number;
  correlationId: string;
  meta?: ResponseMeta;
  source: "live" | "dev-mock" | "preview";
}

export interface PaginatedApiResult<T> {
  items: T[];
  pagination: PaginationMeta;
  status: number;
  correlationId: string;
  meta?: ResponseMeta;
  source: "live" | "dev-mock" | "preview";
}

export interface FilterCapabilityMetadata<
  TSupported extends string = string,
  TIgnored extends string = string,
  TUnsupported extends string = string,
> {
  readonly supported: readonly TSupported[];
  readonly ignoredByBackend: readonly TIgnored[];
  readonly unsupportedByBackend: readonly TUnsupported[];
}
