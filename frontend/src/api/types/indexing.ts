/** Backend IndexingJobStatus. */
export type IndexingJobStatus = 'PROCESSING' | 'SUCCESS' | 'FAILED';

/** One indexing run of one commit of a repository (one tracked branch). */
export interface IndexingJobResponse {
  id: number;
  repo_id: number;
  commit_sha: string;
  status: IndexingJobStatus;
  progress_pct: number;
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

export interface TriggerIndexingRequest {
  /** Index the head again even if every project is already indexed at it. */
  force?: boolean;
}

export interface TriggerWorkspaceIndexingRequest {
  /** Only repositories whose status is UNINDEXED, OUTDATED or FAILED. Defaults to true. */
  only_outdated?: boolean;
}

export type SkipReason = 'PROCESSING' | 'NO_PROJECTS' | 'UP_TO_DATE';

export interface WorkspaceIndexingResult {
  created: IndexingJobResponse[];
  skipped: { repo_id: number; reason: SkipReason }[];
}
