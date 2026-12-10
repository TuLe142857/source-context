import { keepPreviousData, useMutation, useQuery } from '@tanstack/react-query';
import {
  listWorkspaceIndexingJobsApi,
  triggerRepositoryIndexApi,
  triggerWorkspaceIndexApi,
} from '@/api/indexing.api';
import type { TriggerWorkspaceIndexingRequest } from '@/api/types/indexing';
import {
  indexingJobsKey,
  useInvalidateRepositories,
} from '@/features/repositories/useRepositories';

/** One page of a workspace's indexing jobs, newest first; polls while a job on the page is running. */
export function useWorkspaceIndexingJobsQuery(workspaceId: number, page: number, perPage = 20) {
  return useQuery({
    queryKey: [...indexingJobsKey(workspaceId), { page, perPage }],
    queryFn: () => listWorkspaceIndexingJobsApi(workspaceId, { page, per_page: perPage }),
    enabled: Number.isFinite(workspaceId),
    placeholderData: keepPreviousData,
    refetchInterval: (query) =>
      query.state.data?.items.some((job) => job.status === 'PROCESSING') ? 5000 : false,
  });
}

/** Indexes the head commit of one repository; `force` re-indexes an already indexed head. */
export function useTriggerRepositoryIndexMutation(workspaceId: number) {
  const invalidate = useInvalidateRepositories(workspaceId);
  return useMutation({
    mutationFn: ({ repositoryId, force }: { repositoryId: number; force?: boolean }) =>
      triggerRepositoryIndexApi(repositoryId, force ? { force: true } : undefined),
    onSuccess: invalidate,
  });
}

export function useTriggerWorkspaceIndexMutation(workspaceId: number) {
  const invalidate = useInvalidateRepositories(workspaceId);
  return useMutation({
    mutationFn: (data?: TriggerWorkspaceIndexingRequest) =>
      triggerWorkspaceIndexApi(workspaceId, data),
    onSuccess: invalidate,
  });
}
