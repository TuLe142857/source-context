import type { Schemas } from './schema';

export type IndexingJobStatus = Schemas['IndexingJobStatus'];
/** One indexing run of one commit of a repository (one tracked branch). */
export type IndexingJobResponse = Schemas['IndexingJobResponse'];
export type TriggerIndexingRequest = Schemas['TriggerIndexingRequest'];
export type TriggerWorkspaceIndexingRequest = Schemas['TriggerWorkspaceIndexingRequest'];
export type WorkspaceIndexingResult = Schemas['WorkspaceIndexingResult'];
export type SkippedRepository = Schemas['SkippedRepository'];

/**
 * Reasons the backend sends today for a skipped repository. The API types `reason` as a plain
 * string, so always handle an unknown value too.
 */
export const KNOWN_SKIP_REASONS = ['PROCESSING', 'NO_PROJECTS', 'UP_TO_DATE'] as const;
export type SkipReason = (typeof KNOWN_SKIP_REASONS)[number];
