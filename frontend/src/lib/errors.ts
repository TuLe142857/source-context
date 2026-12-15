import { ApiError, ErrorCode } from '@/api/types/common';
import i18n from '@/i18n';

/** The error code to show for any thrown value; anything that is not an ApiError is UNKNOWN_ERROR. */
export function getErrorCode(error: unknown): ErrorCode {
  return error instanceof ApiError ? error.code : ErrorCode.UNKNOWN_ERROR;
}

/**
 * The message to show for a failed request, in the active language. API errors are shown by
 * their error code (`errors:<code>`), never with the backend's own text. Inside a component
 * prefer `useErrorMessage()`, which also re-renders on a language change.
 */
export function getErrorMessage(error: unknown): string {
  return i18n.t(getErrorCode(error), { ns: 'errors' });
}
