import { env } from "@/lib/env";
import { generateCorrelationId } from "@/lib/utils/correlation";
import type { ApiResult, PaginatedApiResult } from "@/types/api";
import { ApiClientError, normalizeBackendError } from "./errors";
import { parsePaginatedResponse, parseSingleResponse } from "./parser";

export type HttpMethod = "GET" | "POST" | "PUT" | "PATCH" | "DELETE";

export interface ApiRequestOptions<TBody = unknown> {
  method?: HttpMethod;
  body?: TBody;
  query?: Record<string, string | number | boolean | null | undefined>;
  headers?: Record<string, string>;
  correlationId?: string;
  idempotencyKey?: string;
  signal?: AbortSignal;
  timeoutMs?: number;
  fetchImpl?: typeof fetch;
}

export interface ApiClientConfig {
  baseUrl?: string;
  timeoutMs?: number;
  onUnauthorized?: (error: ApiClientError) => void;
  fetchImpl?: typeof fetch;
}

function buildUrl(
  baseUrl: string,
  path: string,
  query?: ApiRequestOptions["query"],
): string {
  let normalizedBase = baseUrl.replace(/\/+$/, "");
  if (typeof window === "undefined" && normalizedBase.startsWith("/")) {
    const serverTarget = (
      process.env.API_PROXY_TARGET ?? "http://127.0.0.1:8000"
    ).replace(/\/+$/, "");
    normalizedBase =
      normalizedBase === "/api/backend"
        ? serverTarget
        : `${serverTarget}${normalizedBase}`;
  }
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  const fullUrl = `${normalizedBase}${normalizedPath}`;

  if (!query) {
    return fullUrl;
  }

  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined && value !== null && value !== "") {
      params.set(key, String(value));
    }
  }
  const qs = params.toString();
  return qs ? `${fullUrl}?${qs}` : fullUrl;
}

async function parseResponseBody(response: Response): Promise<unknown> {
  if (response.status === 204 || response.status === 205) {
    return undefined;
  }
  const contentType = response.headers.get("content-type") ?? "";
  const text = await response.text();
  if (!text) {
    return undefined;
  }
  if (contentType.includes("application/json") || text.trim().startsWith("{") || text.trim().startsWith("[")) {
    try {
      return JSON.parse(text) as unknown;
    } catch {
      return text;
    }
  }
  return text;
}

export class PsychHubApiClient {
  private readonly baseUrl: string;
  private readonly defaultTimeoutMs: number;
  private readonly onUnauthorized?: (error: ApiClientError) => void;
  private readonly defaultFetch?: typeof fetch;

  constructor(config: ApiClientConfig = {}) {
    this.baseUrl = (config.baseUrl ?? env.apiBaseUrl).replace(/\/+$/, "");
    this.defaultTimeoutMs = config.timeoutMs ?? env.apiTimeoutMs;
    this.onUnauthorized = config.onUnauthorized;
    this.defaultFetch = config.fetchImpl;
  }

  getBaseUrl(): string {
    return this.baseUrl;
  }

  private async executeRaw<TBody = unknown>(
    path: string,
    options: ApiRequestOptions<TBody> = {},
  ): Promise<{
    payload: unknown;
    status: number;
    correlationId: string;
  }> {
    const method = options.method ?? "GET";
    const url = buildUrl(this.baseUrl, path, options.query);
    const correlationId = options.correlationId ?? generateCorrelationId();
    const fetchFn = options.fetchImpl ?? this.defaultFetch ?? globalThis.fetch;

    if (typeof fetchFn !== "function") {
      throw new ApiClientError({
        status: 0,
        errorCode: "FETCH_UNAVAILABLE",
        message: "Fetch API is not available in the current runtime.",
        correlationId,
        requestUrl: url,
        isNetworkError: true,
      });
    }

    const headers = new Headers(options.headers);
    headers.set("Accept", "application/json");
    headers.set("X-Correlation-ID", correlationId);
    headers.set("X-Request-ID", correlationId);

    if (options.idempotencyKey) {
      headers.set("X-Idempotency-Key", options.idempotencyKey);
    }

    let serializedBody: BodyInit | undefined;
    if (options.body !== undefined) {
      if (options.body instanceof FormData) {
        serializedBody = options.body;
      } else {
        if (!headers.has("Content-Type")) {
          headers.set("Content-Type", "application/json");
        }
        serializedBody = JSON.stringify(options.body);
      }
    }

    const controller = new AbortController();
    const timeoutMs = options.timeoutMs ?? this.defaultTimeoutMs;
    let timedOut = false;

    const timeoutHandle = setTimeout(() => {
      timedOut = true;
      controller.abort();
    }, timeoutMs);

    const onExternalAbort = () => controller.abort();
    if (options.signal) {
      if (options.signal.aborted) {
        clearTimeout(timeoutHandle);
        throw new ApiClientError({
          status: 0,
          errorCode: "REQUEST_ABORTED",
          message: "Request was aborted before dispatch.",
          correlationId,
          requestUrl: url,
          isNetworkError: true,
        });
      }
      options.signal.addEventListener("abort", onExternalAbort, { once: true });
    }

    try {
      const response = await fetchFn(url, {
        method,
        headers,
        body: serializedBody,
        // Cookie-based session authentication: always include credentials, never localStorage tokens
        credentials: "include",
        signal: controller.signal,
      });

      const responseCorrelationId =
        response.headers.get("X-Correlation-ID") ||
        response.headers.get("X-Request-ID") ||
        correlationId;

      const payload = await parseResponseBody(response);

      if (!response.ok) {
        const error = normalizeBackendError({
          status: response.status,
          payload,
          fallbackCorrelationId: responseCorrelationId,
          responseHeaders: response.headers,
          requestUrl: url,
        });
        if (error.isAuthError && this.onUnauthorized) {
          this.onUnauthorized(error);
        }
        throw error;
      }

      return {
        payload,
        status: response.status,
        correlationId: responseCorrelationId,
      };
    } catch (err) {
      if (err instanceof ApiClientError) {
        throw err;
      }
      if (timedOut) {
        throw new ApiClientError({
          status: 0,
          errorCode: "REQUEST_TIMEOUT",
          message: `Request timed out after ${timeoutMs} ms.`,
          correlationId,
          requestUrl: url,
          isNetworkError: true,
          isTimeoutError: true,
          cause: err,
        });
      }
      throw new ApiClientError({
        status: 0,
        errorCode: "NETWORK_ERROR",
        message:
          err instanceof Error
            ? `Network request failed: ${err.message}`
            : "Network request failed.",
        correlationId,
        requestUrl: url,
        isNetworkError: true,
        cause: err,
      });
    } finally {
      clearTimeout(timeoutHandle);
      if (options.signal) {
        options.signal.removeEventListener("abort", onExternalAbort);
      }
    }
  }

  async request<TResponse, TBody = unknown>(
    path: string,
    options?: ApiRequestOptions<TBody>,
  ): Promise<ApiResult<TResponse>> {
    const { payload, status, correlationId } = await this.executeRaw<TBody>(
      path,
      options,
    );
    return parseSingleResponse<TResponse>({
      payload,
      status,
      headerCorrelationId: correlationId,
    });
  }

  async requestPaginated<TItem, TBody = unknown>(
    path: string,
    options?: ApiRequestOptions<TBody>,
  ): Promise<PaginatedApiResult<TItem>> {
    const { payload, status, correlationId } = await this.executeRaw<TBody>(
      path,
      options,
    );
    return parsePaginatedResponse<TItem>({
      payload,
      status,
      headerCorrelationId: correlationId,
    });
  }

  get<TResponse>(
    path: string,
    options?: Omit<ApiRequestOptions<never>, "method" | "body">,
  ): Promise<ApiResult<TResponse>> {
    return this.request<TResponse>(path, { ...options, method: "GET" });
  }

  getPaginated<TItem>(
    path: string,
    options?: Omit<ApiRequestOptions<never>, "method" | "body">,
  ): Promise<PaginatedApiResult<TItem>> {
    return this.requestPaginated<TItem>(path, { ...options, method: "GET" });
  }

  post<TResponse, TBody = unknown>(
    path: string,
    body?: TBody,
    options?: Omit<ApiRequestOptions<TBody>, "method" | "body">,
  ): Promise<ApiResult<TResponse>> {
    return this.request<TResponse, TBody>(path, {
      ...options,
      method: "POST",
      body,
    });
  }

  put<TResponse, TBody = unknown>(
    path: string,
    body?: TBody,
    options?: Omit<ApiRequestOptions<TBody>, "method" | "body">,
  ): Promise<ApiResult<TResponse>> {
    return this.request<TResponse, TBody>(path, {
      ...options,
      method: "PUT",
      body,
    });
  }

  patch<TResponse, TBody = unknown>(
    path: string,
    body?: TBody,
    options?: Omit<ApiRequestOptions<TBody>, "method" | "body">,
  ): Promise<ApiResult<TResponse>> {
    return this.request<TResponse, TBody>(path, {
      ...options,
      method: "PATCH",
      body,
    });
  }

  delete<TResponse = void>(
    path: string,
    options?: Omit<ApiRequestOptions<never>, "method" | "body">,
  ): Promise<ApiResult<TResponse>> {
    return this.request<TResponse>(path, { ...options, method: "DELETE" });
  }
}

export const apiClient = new PsychHubApiClient();
