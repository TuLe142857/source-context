import i18n from 'i18next';
import resourcesToBackend from 'i18next-resources-to-backend';
import { initReactI18next } from 'react-i18next';
import enCommon from './locales/en/common.json';
import enErrors from './locales/en/errors.json';
import enValidation from './locales/en/validation.json';
import viCommon from './locales/vi/common.json';
import viErrors from './locales/vi/errors.json';
import viValidation from './locales/vi/validation.json';
import {
  DEFAULT_LANGUAGE,
  SUPPORTED_LANGUAGES,
  isLanguage,
  readStoredLanguage,
  writeStoredLanguage,
} from './config';

export const DEFAULT_NAMESPACE = 'common';

/** Every namespace except the bundled ones, each in its own chunk, loaded on first use. */
const lazyNamespaces = import.meta.glob<Record<string, unknown>>(
  [
    './locales/*/*.json',
    '!./locales/*/common.json',
    '!./locales/*/errors.json',
    '!./locales/*/validation.json',
  ],
  { import: 'default' }
);

/**
 * `common`, `errors` and `validation` are bundled: the first render and any error message never wait. Components that use another namespace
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
      en: { common: enCommon, errors: enErrors, validation: enValidation },
      vi: { common: viCommon, errors: viErrors, validation: viValidation },
    },
    partialBundledLanguages: true,
    lng: readStoredLanguage(),
    fallbackLng: DEFAULT_LANGUAGE,
    supportedLngs: SUPPORTED_LANGUAGES,
    ns: [DEFAULT_NAMESPACE, 'errors', 'validation'],
    defaultNS: DEFAULT_NAMESPACE,
    interpolation: { escapeValue: false },
    returnNull: false,
  });

function syncDocumentLanguage(language: string): void {
  if (isLanguage(language)) {
    document.documentElement.lang = language;
  }
}

/** Namespace names of the lazy files, e.g. `workspace`, `settings`. */
const LAZY_NAMESPACES = [
  ...new Set(
    Object.keys(lazyNamespaces).map((path) => path.split('/').pop()!.replace('.json', ''))
  ),
];

// Start fetching every namespace of the active language right away, in parallel with the first
// API calls, so a page never waits for its translations one chunk after another.
void i18n.loadNamespaces(LAZY_NAMESPACES);

syncDocumentLanguage(i18n.language);
i18n.on('languageChanged', (language) => {
  syncDocumentLanguage(language);
  if (isLanguage(language)) {
    writeStoredLanguage(language);
  }
});

export default i18n;
