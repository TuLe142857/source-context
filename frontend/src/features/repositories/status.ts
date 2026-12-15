import type { ProjectResponse } from '@/api/types/project';
import type { RepositoryIndexStatus } from '@/api/types/repository';
import type { StatusTone } from '@/components/ui/status-dot';

/** DESIGN.md §2 Status → colour. */
export const repositoryTone: Record<RepositoryIndexStatus, StatusTone> = {
  INDEXED: 'ok',
  INDEXING: 'accent',
  OUTDATED: 'warn',
  FAILED: 'err',
  UNINDEXED: 'none',
};

export const projectTone: Record<ProjectResponse['index_status'], StatusTone> = {
  INDEXED: 'ok',
  OUTDATED: 'warn',
  UNINDEXED: 'none',
};
