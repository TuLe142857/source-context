import { setRequestLanguage } from '@/api/http';
import i18n from '@/i18n';
import { DEFAULT_LANGUAGE } from '@/i18n/config';

/** Keeps the `Accept-Language` header of API requests on the UI language. Call once at startup. */
export function setupApiLanguage(): void {
  setRequestLanguage(i18n.resolvedLanguage ?? DEFAULT_LANGUAGE);
  i18n.on('languageChanged', setRequestLanguage);
}
