import type { Schemas } from './schema';

/**
 * Mirrors backend/app/core/response.py and backend/app/core/error_code.py.
 *
 * Endpoints that return the {success, data, message} envelope (e.g. /auth/*)
 * are unwrapped by `src/api/http.ts`, so callers always get `data` directly;
 * endpoints that still return raw payloads pass through unchanged.
 */

export type PaginationMeta = Schemas['PaginationMeta'];

export interface ApiSuccessResponse<T> {
  success: true;
  data: T;
  message: string | null;
}

export interface ApiPaginationResponse<T> {
  success: true;
  data: T[];
  message: string | null;
  meta: PaginationMeta;
}

/**
 * A paginated list as returned by the http client: the interceptor keeps the
 * envelope's `meta` next to the items instead of dropping it.
 */
export interface Paginated<T> {
  items: T[];
  meta: PaginationMeta;
}

export type ApiErrorResponse = Schemas['ResponseErrorSchema'];

export type ApiResponse<T> = ApiSuccessResponse<T> | ApiErrorResponse;

/**
 * Mirrors ErrorCode.error_code string values in backend/app/core/error_code.py
 * exactly. Written as a const object + derived union (not a TS `enum`) since
 * this project's tsconfig enables `erasableSyntaxOnly`.
 */
export const ErrorCode = {
  UNKNOWN_ERROR: 'UNKNOWN_ERROR',
  SYSTEM_ERROR: 'SYSTEM_ERROR',
  UNAUTHORIZED_ERROR: 'UNAUTHORIZED_ERROR',
  INVALID_CREDENTIALS: 'INVALID_CREDENTIALS',
  JWT_TOKEN_REVOKED: 'JWT_TOKEN_REVOKED',
  JWT_TOKEN_EXPIRED: 'JWT_TOKEN_EXPIRED',
  JWT_TOKEN_NOT_FRESH: 'JWT_TOKEN_NOT_FRESH',
  INVALID_JWT_TOKEN: 'INVALID_JWT_TOKEN',
  INVALID_REFRESH_TOKEN: 'INVALID_REFRESH_TOKEN',
  LOGIN_FAILED: 'LOGIN_FAILED',
  FORBIDDEN: 'FORBIDDEN',
  USER_NOT_ACTIVE: 'USER_NOT_ACTIVE',
  BAD_REQUEST: 'BAD_REQUEST',
  VALIDATION_ERROR: 'VALIDATION_ERROR',
  INVALID_CODE: 'INVALID_CODE',
  CODE_EXPIRED: 'CODE_EXPIRED',
  ACTION_ALREADY_PERFORMED: 'ACTION_ALREADY_PERFORMED',
  ACTION_CONFLICT: 'ACTION_CONFLICT',
  RESOURCE_NOT_FOUND: 'RESOURCE_NOT_FOUND',
  RESOURCE_ALREADY_EXISTS: 'RESOURCE_ALREADY_EXISTS',
  RESOURCE_CONFLICT: 'RESOURCE_CONFLICT',
  RESOURCE_NOT_AVAILABLE: 'RESOURCE_NOT_AVAILABLE',
  RESOURCE_IN_USE: 'RESOURCE_IN_USE',
  RATE_LIMIT_EXCEEDED: 'RATE_LIMIT_EXCEEDED',
  DATA_INTEGRITY_ERROR: 'DATA_INTEGRITY_ERROR',
  FILE_TOO_LARGE: 'FILE_TOO_LARGE',
  UNSUPPORTED_FILE_TYPE: 'UNSUPPORTED_FILE_TYPE',
  FILE_UPLOAD_FAILED: 'FILE_UPLOAD_FAILED',
  /** Client-side only: FastAPI's default HTTPValidationError shape, not a backend ErrorCode. */
  VALIDATION_ERROR_DETAIL: 'VALIDATION_ERROR_DETAIL',
  /** Client-side only: no response at all (offline, DNS, CORS, server down). */
  NETWORK_ERROR: 'NETWORK_ERROR',
  /** Client-side only: the access token was rejected and could not be refreshed. */
  SESSION_EXPIRED: 'SESSION_EXPIRED',
} as const;

export type ErrorCode = (typeof ErrorCode)[keyof typeof ErrorCode];

/** One entry of FastAPI's default `HTTPValidationError.detail[]`. */
export type ValidationErrorDetail = Schemas['ValidationError'];

/**
 * Normalized error thrown by the axios response interceptor for every
 * failed request, regardless of whether the backend responded with the
 * legacy raw-`detail` validation shape or the unified error envelope.
 */
export class ApiError extends Error {
  readonly code: ErrorCode;
  readonly status: number | null;
  readonly fieldErrors?: Record<string, string>;

  constructor(
    code: ErrorCode,
    message: string,
    status: number | null = null,
    fieldErrors?: Record<string, string>
  ) {
    super(message);
    this.name = 'ApiError';
    this.code = code;
    this.status = status;
    this.fieldErrors = fieldErrors;
  }
}
