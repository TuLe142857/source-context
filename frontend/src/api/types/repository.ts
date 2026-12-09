import type { IndexingJobResponse } from './indexing';
import type { ProjectResponse } from './project';

/** Computed from the indexing job of the repository head (backend RepositoryIndexStatus). */
export type RepositoryIndexStatus = 'UNINDEXED' | 'INDEXING' | 'INDEXED' | 'OUTDATED' | 'FAILED';

/**
 * One tracked branch of a GitHub repository in a workspace. The same GitHub
 * repository tracked on two branches is two RepositoryResponse.
 */
export interface RepositoryResponse {
  id: number;
  workspace_id: number;
  /** "owner/repo" */
  name: string;
  /** Normalized: https://github.com/owner/repo (lower case). */
  git_url: string;
  branch_name: string;
  /** Latest commit of the branch on GitHub, moved by push webhooks or /sync. */
  head_commit_sha: string;
  auto_index: boolean;
  index_status: RepositoryIndexStatus;
  added_by_user_id: number | null;
  created_at: string;
  /** Most recently updated job of the repository, for any commit. */
  latest_job: IndexingJobResponse | null;
  projects: ProjectResponse[];
}

/** Sub-projects and auto_index are configured afterwards, on the repository. */
export interface RepositoryCreateRequest {
  git_url: string;
  branch_name: string;
}

export interface RepositoryUpdateRequest {
  auto_index: boolean;
}

export interface RepositoryListParams {
  git_url?: string;
  branch_name?: string;
  index_status?: RepositoryIndexStatus;
  auto_index?: boolean;
}

/** GET /github/branches: remote branches of a GitHub repository, default branch first. */
export interface RemoteBranchesResponse {
  git_url: string;
  owner: string;
  repo_name: string;
  default_branch: string | null;
  branches: string[];
}
