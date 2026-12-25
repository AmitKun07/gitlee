import {
  DEFAULT_REQUEST_TIMEOUT_MS,
  getApiBaseUrl,
  resolveApiUrl,
  shouldUseSameOriginProxy,
  validateApiBaseUrl,
} from "@/lib/api/config";
import {
  ApiError,
  classifyHttpStatus,
  extractBackendErrorDetail,
  parseRetryAfterSeconds,
} from "@/lib/api/errors";

export type QueryParamValue = string | number | boolean | null | undefined;
export type QueryParams = Record<string, QueryParamValue>;

export interface ApiRequestOptions<TBody = unknown> {
  method?: "GET" | "POST" | "PATCH" | "PUT" | "DELETE";
  params?: QueryParams;
  body?: TBody;
  signal?: AbortSignal;
  headers?: HeadersInit;
  timeoutMs?: number;
  baseUrl?: string;
}

export interface ApiClientConfig {
  baseUrl?: string;
  timeoutMs?: number;
  fetchImpl?: typeof fetch;
}

function defaultStatusMessage(status: number): string {
  switch (status) {
    case 400:
      return "Invalid request payload.";
    case 401:
      return "Authentication is required to access this resource.";
    case 403:
      return "You do not have permission to perform this action.";
    case 404:
      return "Requested resource was not found.";
    case 409:
      return "Resource state conflict.";
    case 422:
      return "Request validation failed.";
    case 429:
      return "Too many requests. Please try again shortly.";
    case 502:
    case 503:
    case 504:
      return "Gitlee backend or external provider is temporarily unavailable.";
    default:
      return status >= 500
        ? `Internal backend error (${status}).`
        : `Request failed with status ${status}.`;
  }
}

export class ApiClient {
  private readonly baseUrlOverride?: string;
  private readonly defaultTimeoutMs: number;
  private readonly fetchImpl?: typeof fetch;

  constructor(config?: ApiClientConfig) {
    this.baseUrlOverride = config?.baseUrl;
    this.defaultTimeoutMs = config?.timeoutMs ?? DEFAULT_REQUEST_TIMEOUT_MS;
    this.fetchImpl = config?.fetchImpl;
  }

  public getBaseUrl(): string {
    return (this.baseUrlOverride ?? getApiBaseUrl()).replace(/\/+$/, "");
  }

  public async request<TResponse, TBody = unknown>(
    path: string,
    options: ApiRequestOptions<TBody> = {},
  ): Promise<TResponse> {
    const rawBaseUrl = this.baseUrlOverride ?? options.baseUrl ?? getApiBaseUrl();
    const configValidation = validateApiBaseUrl(rawBaseUrl);
    const useProxy =
      !this.baseUrlOverride &&
      !options.baseUrl &&
      typeof window !== "undefined" &&
      shouldUseSameOriginProxy(configValidation.baseUrl, window.location.hostname);

    const effectiveBase = useProxy ? "" : configValidation.baseUrl;
    const url = resolveApiUrl(path, { baseUrl: effectiveBase, params: options.params });

    if (
      !configValidation.valid &&
      (configValidation.reason !== "missing" ||
        typeof window === "undefined" ||
        process.env.NODE_ENV === "production")
    ) {
      throw new ApiError({
        status: null,
        category: "configuration",
        message:
          configValidation.message ??
          "Gitlee API base URL is not configured (set NEXT_PUBLIC_API_BASE_URL).",
        url,
      });
    }

    const fetchFn = this.fetchImpl ?? globalThis.fetch;
    if (!fetchFn) {
      throw new ApiError({
        status: null,
        category: "configuration",
        message: "Fetch API is unavailable in this runtime.",
        url,
      });
    }

    const timeoutMs = options.timeoutMs ?? this.defaultTimeoutMs;
    const timeoutController = new AbortController();
    let timedOut = false;
    const timerId = setTimeout(() => {
      timedOut = true;
      timeoutController.abort();
    }, timeoutMs);

    const externalSignal = options.signal;
    const onExternalAbort = () => timeoutController.abort();
    if (externalSignal) {
      if (externalSignal.aborted) {
        clearTimeout(timerId);
        throw new ApiError({
          status: null,
          category: "aborted",
          message: "Request was aborted.",
          url,
        });
      }
      externalSignal.addEventListener("abort", onExternalAbort, { once: true });
    }

    const headers = new Headers(options.headers);
    if (!headers.has("Accept")) {
      headers.set("Accept", "application/json");
    }

    let serializedBody: BodyInit | undefined;
    if (options.body !== undefined) {
      if (
        typeof options.body === "string" ||
        options.body instanceof FormData ||
        options.body instanceof URLSearchParams
      ) {
        serializedBody = options.body;
      } else {
        if (!headers.has("Content-Type")) {
          headers.set("Content-Type", "application/json");
        }
        serializedBody = JSON.stringify(options.body);
      }
    }

    let response: Response;
    try {
      response = await fetchFn(url, {
        method: options.method ?? "GET",
        headers,
        body: serializedBody,
        credentials: "include",
        signal: timeoutController.signal,
      });
    } catch (error) {
      if (timedOut) {
        throw new ApiError({
          status: null,
          category: "timeout",
          message: `Request timed out after ${timeoutMs}ms.`,
          url,
          cause: error,
        });
      }
      if (externalSignal?.aborted) {
        throw new ApiError({
          status: null,
          category: "aborted",
          message: "Request was cancelled.",
          url,
          cause: error,
        });
      }
      throw new ApiError({
        status: null,
        category: "network",
        message:
          error instanceof Error && error.message
            ? `Network error: ${error.message}`
            : "Unable to reach the Gitlee backend.",
        url,
        cause: error,
      });
    } finally {
      clearTimeout(timerId);
      if (externalSignal) {
        externalSignal.removeEventListener("abort", onExternalAbort);
      }
    }

    const rawText = await response.text();
    const hasBody = rawText.trim().length > 0;
    let parsedJson: unknown = undefined;
    let jsonParseError: unknown = null;

    if (hasBody) {
      try {
        parsedJson = JSON.parse(rawText) as unknown;
      } catch (err) {
        jsonParseError = err;
      }
    }

    if (!response.ok) {
      const category = classifyHttpStatus(response.status);
      const extracted = extractBackendErrorDetail(parsedJson);
      const message = extracted.message ?? defaultStatusMessage(response.status);
      throw new ApiError({
        status: response.status,
        category,
        message,
        details: extracted.details,
        url,
        retryAfterSeconds: parseRetryAfterSeconds(response.headers.get("retry-after")),
      });
    }

    if (response.status === 204 || !hasBody) {
      return undefined as TResponse;
    }

    if (jsonParseError !== null) {
      throw new ApiError({
        status: response.status,
        category: "parse_error",
        message: "Received invalid JSON response from Gitlee backend.",
        url,
        cause: jsonParseError,
      });
    }

    return parsedJson as TResponse;
  }

  public get<TResponse>(
    path: string,
    options?: Omit<ApiRequestOptions<never>, "method" | "body">,
  ): Promise<TResponse> {
    return this.request<TResponse>(path, { ...options, method: "GET" });
  }

  public post<TResponse, TBody = unknown>(
    path: string,
    body?: TBody,
    options?: Omit<ApiRequestOptions<TBody>, "method" | "body">,
  ): Promise<TResponse> {
    return this.request<TResponse, TBody>(path, { ...options, method: "POST", body });
  }

  public patch<TResponse, TBody = unknown>(
    path: string,
    body: TBody,
    options?: Omit<ApiRequestOptions<TBody>, "method" | "body">,
  ): Promise<TResponse> {
    return this.request<TResponse, TBody>(path, { ...options, method: "PATCH", body });
  }

  public put<TResponse, TBody = unknown>(
    path: string,
    body: TBody,
    options?: Omit<ApiRequestOptions<TBody>, "method" | "body">,
  ): Promise<TResponse> {
    return this.request<TResponse, TBody>(path, { ...options, method: "PUT", body });
  }

  public delete<TResponse>(
    path: string,
    options?: Omit<ApiRequestOptions<never>, "method" | "body">,
  ): Promise<TResponse> {
    return this.request<TResponse>(path, { ...options, method: "DELETE" });
  }
}

export const apiClient = new ApiClient();

export function apiRequest<TResponse, TBody = unknown>(
  path: string,
  options?: ApiRequestOptions<TBody>,
): Promise<TResponse> {
  return apiClient.request<TResponse, TBody>(path, options);
}
