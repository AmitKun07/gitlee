export { ApiClient, apiClient, apiRequest } from "@/lib/api/client";
export type { ApiClientConfig, ApiRequestOptions, QueryParams, QueryParamValue } from "@/lib/api/client";
export {
  DEFAULT_REQUEST_TIMEOUT_MS,
  areHostnamesSameSite,
  getApiBaseUrl,
  getEffectiveBrowserBaseUrl,
  getSiteUrl,
  resolveApiUrl,
  shouldUseSameOriginProxy,
  validateApiBaseUrl,
} from "@/lib/api/config";
export type { ApiConfigValidation } from "@/lib/api/config";
export {
  ApiError,
  classifyHttpStatus,
  extractBackendErrorDetail,
  formatApiError,
  isApiError,
  isProviderUnavailableError,
  isRetryableApiError,
  isValidationApiError,
  parseRetryAfterSeconds,
} from "@/lib/api/errors";
export type { ApiErrorOptions } from "@/lib/api/errors";
