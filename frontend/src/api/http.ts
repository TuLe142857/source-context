import axios, { type AxiosError, type InternalAxiosRequestConfig } from 'axios';
import { ApiError, ErrorCode, type ApiErrorResponse } from './types/common';

/**
 * Auth is cookie based: the backend sets the access and refresh tokens as
 * HttpOnly cookies on login / register / refresh and clears them on logout.
 * The frontend never reads or stores a token itself; it only has to send
 * the cookies (`withCredentials`) and call /auth/refresh when the access
 * token is rejected.
 *
 * The API is always reached directly at VITE_API_BASE_URL (absolute URL,
 * including /api/v1), in dev as in prod: there is no dev-server proxy.
 */
const BASE_URL = import.meta.env.VITE_API_BASE_URL;
if (!BASE_URL) {
  throw new Error('VITE_API_BASE_URL is not set, e.g. http://localhost:8000/api/v1');
}

export const http = axios.create({
  baseURL: BASE_URL,
  withCredentials: true,
  headers: {
    'Content-Type': 'application/json',
  },
});

/** Bare client for /auth/refresh and /auth/logout, so they never go through the retry interceptor. */
const authClient = axios.create({
  baseURL: BASE_URL,
  withCredentials: true,
  headers: {
    'Content-Type': 'application/json',
  },
});

// ---------------------------------------------------------------------------
// Language
// ---------------------------------------------------------------------------

/**
 * Sends the UI language as `Accept-Language` on every request (the backend may translate
 * later). Wired to i18n in src/lib/apiLanguage.ts, so this module stays free of i18n imports.
 */
export function setRequestLanguage(language: string): void {
  http.defaults.headers.common['Accept-Language'] = language;
  authClient.defaults.headers.common['Accept-Language'] = language;
}

// ---------------------------------------------------------------------------
// Session expiry hook
// ---------------------------------------------------------------------------

type SessionExpiredHandler = () => void;

let sessionExpiredHandler: SessionExpiredHandler | null = null;

/**
 * Registers what to do when the session cannot be refreshed (refresh token
 * missing, invalid or expired): clear app state and go to the login page.
 * Wired up once in main.tsx to keep this module free of store/router imports.
 */
export function setSessionExpiredHandler(handler: SessionExpiredHandler | null): void {
  sessionExpiredHandler = handler;
}

/** Asks the backend to clear the HttpOnly auth cookies. Never throws. */
export async function clearServerSession(): Promise<void> {
  try {
    await authClient.post('/auth/logout');
  } catch {
    // Best effort: the session is being dropped locally anyway.
  }
}

let sessionExpiring = false;

function expireSession(): void {
  if (sessionExpiring) return;
  sessionExpiring = true;
  void clearServerSession().finally(() => {
    sessionExpiring = false;
  });
  sessionExpiredHandler?.();
}

// ---------------------------------------------------------------------------
// Access token refresh
// ---------------------------------------------------------------------------

/** 401 codes meaning "the access token is missing/expired/revoked": worth one refresh attempt. */
const REFRESHABLE_ERROR_CODES = new Set<string>([
  ErrorCode.UNAUTHORIZED_ERROR,
  ErrorCode.JWT_TOKEN_EXPIRED,
  ErrorCode.INVALID_JWT_TOKEN,
  ErrorCode.JWT_TOKEN_REVOKED,
]);

/** Endpoints whose 401 is a real answer (wrong password, bad refresh token...), never refreshed. */
const NO_REFRESH_PATHS = [
  '/auth/login',
  '/auth/refresh',
  '/auth/logout',
  '/auth/register',
  '/auth/password/forgot',
  '/auth/password/reset',
];

interface RetriableRequestConfig extends InternalAxiosRequestConfig {
  _retried?: boolean;
}

let refreshPromise: Promise<void> | null = null;

/**
 * Exchanges the refresh token cookie for a new token pair (set as cookies by
 * the backend). Concurrent callers share one request, because refresh tokens
 * are single use: a second parallel refresh would be rejected.
 */
export function refreshSession(): Promise<void> {
  refreshPromise ??= authClient
    .post('/auth/refresh')
    .then(() => undefined)
    .finally(() => {
      refreshPromise = null;
    });
  return refreshPromise;
}

function shouldRefresh(error: AxiosError): boolean {
  const config = error.config as RetriableRequestConfig | undefined;
  if (!config || config._retried || error.response?.status !== 401) {
    return false;
  }
  const url = config.url ?? '';
  if (NO_REFRESH_PATHS.some((path) => url.startsWith(path))) {
    return false;
  }
  const data: unknown = error.response.data;
  // No envelope (e.g. a proxy 401): still try, the access cookie may just have expired.
  return !isApiErrorResponse(data) || REFRESHABLE_ERROR_CODES.has(data.error_code);
}

// ---------------------------------------------------------------------------
// Response normalization
// ---------------------------------------------------------------------------

interface HttpValidationErrorBody {
  detail: { loc: (string | number)[]; msg: string; type: string }[];
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null;
}

function isApiErrorResponse(value: unknown): value is ApiErrorResponse {
  return isRecord(value) && value.success === false && typeof value.error_code === 'string';
}

function isHttpValidationError(value: unknown): value is HttpValidationErrorBody {
  return isRecord(value) && Array.isArray(value.detail);
}

function asErrorCode(value: string): ErrorCode {
  return (Object.values(ErrorCode) as string[]).includes(value)
    ? (value as ErrorCode)
    : ErrorCode.UNKNOWN_ERROR;
}

function toApiError(error: AxiosError): ApiError {
  if (!error.response) {
    // No answer at all: offline, DNS, CORS or the server is down.
    return new ApiError(ErrorCode.NETWORK_ERROR, error.message || 'Network error', null);
  }
  const status = error.response.status;
  const data: unknown = error.response.data;

  if (isApiErrorResponse(data)) {
    return new ApiError(asErrorCode(data.error_code), data.message ?? 'Request failed', status);
  }

  if (isHttpValidationError(data)) {
    const fieldErrors: Record<string, string> = {};
    for (const item of data.detail) {
      const field = item.loc.at(-1);
      if (typeof field === 'string') {
        fieldErrors[field] = item.msg;
      }
    }
    const message = data.detail[0]?.msg ?? 'Validation error';
    return new ApiError(ErrorCode.VALIDATION_ERROR_DETAIL, message, status, fieldErrors);
  }

  const message =
    (isRecord(data) && typeof data.message === 'string' ? data.message : null) ??
    error.message ??
    'Request failed';
  return new ApiError(ErrorCode.UNKNOWN_ERROR, message, status);
}

/**
 * Unwraps the {success, data, message} envelope, normalizes every failure to
 * an ApiError, and on an expired access token refreshes once and replays the
 * request. If the refresh fails, the session is over: log out.
 */
http.interceptors.response.use(
  (response) => {
    const body: unknown = response.data;
    if (isRecord(body) && typeof body.success === 'boolean') {
      if (body.success === false) {
        const errData = body as unknown as ApiErrorResponse;
        throw new ApiError(
          asErrorCode(errData.error_code),
          errData.message ?? 'Request failed',
          response.status
        );
      }
      // Paginated endpoints: keep `meta` (see Paginated<T>) instead of dropping it.
      if (isRecord(body.meta)) {
        return { ...response, data: { items: body.data, meta: body.meta } };
      }
      return { ...response, data: body.data };
    }
    return response;
  },
  async (error: AxiosError) => {
    if (shouldRefresh(error)) {
      const config = error.config as RetriableRequestConfig;
      config._retried = true;
      try {
        await refreshSession();
      } catch {
        expireSession();
        // The UI translates the code (errors:SESSION_EXPIRED).
        return Promise.reject(new ApiError(ErrorCode.SESSION_EXPIRED, 'Session expired', 401));
      }
      return http(config);
    }

    const apiError = toApiError(error);
    // Even right after a successful refresh the replayed request was rejected: give up.
    if (
      apiError.status === 401 &&
      (error.config as RetriableRequestConfig | undefined)?._retried &&
      REFRESHABLE_ERROR_CODES.has(apiError.code)
    ) {
      expireSession();
    }
    return Promise.reject(apiError);
  }
);
