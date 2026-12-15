import { useTranslation } from 'react-i18next';
import { getErrorCode } from '@/lib/errors';

/**
 * Like `getErrorMessage`, but re-renders the component when the language changes.
 * Use this in components; use `getErrorMessage` in toasts and other code outside React render.
 */
export function useErrorMessage(): (error: unknown) => string {
  const { t } = useTranslation('errors');
  return (error) => t(getErrorCode(error));
}
