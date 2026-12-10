import 'i18next';
import type common from './locales/en/common.json';
import type errors from './locales/en/errors.json';
import type workspace from './locales/en/workspace.json';

/** `en` is the source locale: keys missing from it are TypeScript errors. */
declare module 'i18next' {
  interface CustomTypeOptions {
    defaultNS: 'common';
    resources: {
      common: typeof common;
      errors: typeof errors;
      workspace: typeof workspace;
    };
  }
}
