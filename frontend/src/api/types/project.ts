/** Canonical languages supported by the indexing pipeline (backend SourceLanguage enum). */
export type SourceLanguage = 'python' | 'javascript' | 'typescript';

export const SOURCE_LANGUAGES: SourceLanguage[] = ['python', 'javascript', 'typescript'];

/** Computed from `indexed_commit_sha` vs the repository head (backend ProjectIndexStatus). */
export type ProjectIndexStatus = 'UNINDEXED' | 'INDEXED' | 'OUTDATED';

/**
 * A "Project" in backend vocabulary is an indexing target inside a repository
 * branch (a path + language pair) — NOT the same concept as this app's
 * Workspace. Labeled "Sub-project" in the UI to avoid confusion.
 *
 * `path` is relative to the repository root: '' is the root, sub-directories
 * look like 'backend/' (the backend normalizes whatever is sent).
 */
export interface ProjectResponse {
  id: number;
  repo_id: number;
  path: string;
  language: SourceLanguage;
  indexed_commit_sha: string | null;
  index_status: ProjectIndexStatus;
}

export interface ProjectCreateRequest {
  path: string;
  language: SourceLanguage;
}

/** PATCH /projects/{projectId} — both fields optional. */
export interface ProjectUpdateRequest {
  path?: string;
  language?: SourceLanguage;
}

/** Display form of a project path: the repository root is shown as '/'. */
export function formatProjectPath(path: string): string {
  return path === '' ? '/' : path;
}
