import { afterEach, describe, expect, it } from 'vitest';
import { ApiError, ErrorCode } from '@/api/types/common';
import i18n from '@/i18n';
import { getErrorMessage } from '@/lib/errors';

describe('getErrorMessage', () => {
  afterEach(async () => {
    await i18n.changeLanguage('en');
  });

  it('shows the translated message for the error code, not the backend text', async () => {
    const error = new ApiError(ErrorCode.INVALID_CREDENTIALS, 'raw backend text', 401);

    expect(getErrorMessage(error)).toBe('Incorrect username or password.');

    await i18n.changeLanguage('vi');
    expect(getErrorMessage(error)).toBe('Sai tên đăng nhập hoặc mật khẩu.');
  });

  it('has a message for every error code', () => {
    for (const code of Object.values(ErrorCode)) {
      expect(i18n.exists(code, { ns: 'errors', lng: 'en' }), code).toBe(true);
    }
  });

  it('falls back to the generic message for anything that is not an ApiError', () => {
    expect(getErrorMessage(new Error('TypeError: x is undefined'))).toBe(
      'Something went wrong. Please try again.'
    );
    expect(getErrorMessage('oops')).toBe('Something went wrong. Please try again.');
  });
});
