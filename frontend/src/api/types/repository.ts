import type { QueryOf, Schemas } from './schema';

export type RepositoryIndexStatus = Schemas['RepositoryIndexStatus'];
/** A Repository is one tracked branch of a GitHub repository. */
export type RepositoryResponse = Schemas['RepositoryResponse'];
export type RepositoryCreateRequest = Schemas['RepositoryCreateRequest'];
export type RepositoryUpdateRequest = Schemas['RepositoryUpdateRequest'];
export type RepositoryListParams =
  QueryOf<'list_repositories_api_v1_workspaces__workspace_id__repositories_get'>;
/** GET /github/branches: remote branches of a GitHub repository, default branch first. */
export type RemoteBranchesResponse = Schemas['RemoteBranchesResponse'];
