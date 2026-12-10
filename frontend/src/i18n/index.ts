import i18n from 'i18next';
import resourcesToBackend from 'i18next-resources-to-backend';
import { initReactI18next } from 'react-i18next';
import enCommon from './locales/en/common.json';
import viCommon from './locales/vi/common.json';
import {
  DEFAULT_LANGUAGE,
  SUPPORTED_LANGUAGES,
  isLanguage,
  readStoredLanguage,
  writeStoredLanguage,
} from './config';

export const DEFAULT_NAMESPACE = 'common';

/** Every namespace except the bundled `common`, each in its own chunk, loaded on first use. */
const lazyNamespaces = import.meta.glob<Record<string, unknown>>(
  ['./locales/*/*.json', '!./locales/*/common.json'],
  { import: 'default' }
);

/**
 * `common` is bundled so the first render never waits. Components that use another namespace
 * render under the <Suspense> in app/providers.tsx while it loads.
 */
void i18n
  .use(initReactI18next)
  .use(
    resourcesToBackend(async (language: string, namespace: string) => {
      const load = lazyNamespaces[`./locales/${language}/${namespace}.json`];
      if (!load) {
        throw new Error(`Missing locale file: ${language}/${namespace}.json`);
      }
      return load();
    })
  )
  .init({
    resources: {
      en: { common: enCommon },
      vi: { common: viCommon },
    },
    partialBundledLanguages: true,
    lng: readStoredLanguage(),
    fallbackLng: DEFAULT_LANGUAGE,
    supportedLngs: SUPPORTED_LANGUAGES,
    ns: [DEFAULT_NAMESPACE],
    defaultNS: DEFAULT_NAMESPACE,
    interpolation: { escapeValue: false },
    returnNull: false,
  });

function syncDocumentLanguage(language: string): void {
  if (isLanguage(language)) {
    document.documentElement.lang = language;
  }
}

syncDocumentLanguage(i18n.language);
i18n.on('languageChanged', (language) => {
  syncDocumentLanguage(language);
  if (isLanguage(language)) {
    writeStoredLanguage(language);
  }
});

export default i18n;
