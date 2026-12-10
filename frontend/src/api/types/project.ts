import type { Schemas } from './schema';

export type SourceLanguage = Schemas['SourceLanguage'];

/** Every SourceLanguage, for pickers. `satisfies` fails the build if the backend enum changes. */
export const SOURCE_LANGUAGES = [
  'python',
  'javascript',
  'typescript',
] as const satisfies readonly SourceLanguage[];

export type ProjectIndexStatus = Schemas['ProjectIndexStatus'];
/** A Project is a folder + language inside a repository; `path` is relative to the repository root. */
export type ProjectResponse = Schemas['ProjectResponse'];
export type ProjectCreateRequest = Schemas['ProjectCreateRequest'];
export type ProjectUpdateRequest = Schemas['ProjectUpdateRequest'];
