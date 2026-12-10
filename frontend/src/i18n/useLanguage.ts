import { useTranslation } from 'react-i18next';
import { DEFAULT_LANGUAGE, isLanguage, type Language } from './config';

/** The active language and a setter; the choice is saved to localStorage by src/i18n/index.ts. */
export function useLanguage(): { language: Language; setLanguage: (language: Language) => void } {
  const { i18n } = useTranslation();
  const current = i18n.resolvedLanguage;
  return {
    language: isLanguage(current) ? current : DEFAULT_LANGUAGE,
    setLanguage: (language) => void i18n.changeLanguage(language),
  };
}
