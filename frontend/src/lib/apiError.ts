import { ApiError, type ErrorCode } from '@/api/types/common';

/** Whether a thrown value is an ApiError with one of the given codes. */
export function hasErrorCode(error: unknown, ...codes: ErrorCode[]): error is ApiError {
  return error instanceof ApiError && codes.includes(error.code);
}

/** A 4xx answer about the request itself (as opposed to network or server trouble). */
export function isClientError(error: unknown): error is ApiError {
  return error instanceof ApiError && error.status !== null && error.status < 500;
}
