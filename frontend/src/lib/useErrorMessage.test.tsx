import { act, render, screen } from '@testing-library/react';
import { I18nextProvider } from 'react-i18next';
import { afterEach, describe, expect, it } from 'vitest';
import { ApiError, ErrorCode } from '@/api/types/common';
import i18n from '@/i18n';
import { useErrorMessage } from './useErrorMessage';

function ErrorText({ error }: { error: unknown }) {
  const errorMessage = useErrorMessage();
  return <p>{errorMessage(error)}</p>;
}

describe('useErrorMessage', () => {
  afterEach(async () => {
    await i18n.changeLanguage('en');
  });

  it('follows a language change without a new error', async () => {
    const error = new ApiError(ErrorCode.NETWORK_ERROR, 'Network Error', null);
    render(
      <I18nextProvider i18n={i18n}>
        <ErrorText error={error} />
      </I18nextProvider>
    );
    expect(screen.getByText(/Can't reach the server/)).toBeInTheDocument();

    await act(() => i18n.changeLanguage('vi'));

    expect(screen.getByText(/Không kết nối được máy chủ/)).toBeInTheDocument();
  });
});
