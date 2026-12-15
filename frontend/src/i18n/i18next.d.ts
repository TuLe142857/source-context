import 'i18next';
import type common from './locales/en/common.json';
import type errors from './locales/en/errors.json';
import type auth from './locales/en/auth.json';
import type indexing from './locales/en/indexing.json';
import type repository from './locales/en/repository.json';
import type settings from './locales/en/settings.json';
import type validation from './locales/en/validation.json';
import type workspace from './locales/en/workspace.json';

/** `en` is the source locale: keys missing from it are TypeScript errors. */
declare module 'i18next' {
  interface CustomTypeOptions {
    defaultNS: 'common';
    resources: {
      common: typeof common;
      errors: typeof errors;
      workspace: typeof workspace;
      auth: typeof auth;
      indexing: typeof indexing;
      repository: typeof repository;
      settings: typeof settings;
      validation: typeof validation;
    };
  }
}
