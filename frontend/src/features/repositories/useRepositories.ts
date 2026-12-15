import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  createRepositoryApi,
  deleteRepositoryApi,
  listGitHubBranchesApi,
  listRepositoriesApi,
  syncRepositoryHeadApi,
  updateRepositoryApi,
} from '@/api/repositories.api';
import type { RepositoryCreateRequest, RepositoryResponse } from '@/api/types/repository';

export const repositoriesKey = (workspaceId: number) =>
  ['workspaces', workspaceId, 'repositories'] as const;
export const indexingJobsKey = (workspaceId: number) =>
  ['workspaces', workspaceId, 'indexing-jobs'] as const;

/** A repository whose status will change on its own: poll it. */
export function isRepositoryIndexing(repo: RepositoryResponse): boolean {
  return repo.index_status === 'INDEXING' || repo.latest_job?.status === 'PROCESSING';
}

/** Invalidates everything derived from a workspace's repositories and their jobs. */
export function useInvalidateRepositories(workspaceId: number) {
  const queryClient = useQueryClient();
  return () => {
    void queryClient.invalidateQueries({ queryKey: repositoriesKey(workspaceId) });
    void queryClient.invalidateQueries({ queryKey: indexingJobsKey(workspaceId) });
  };
}

/** Repositories (one per tracked branch) of a workspace; polls while one of them is indexing. */
export function useRepositoriesQuery(workspaceId: number) {
  return useQuery({
    queryKey: repositoriesKey(workspaceId),
    queryFn: () => listRepositoriesApi(workspaceId),
    enabled: Number.isFinite(workspaceId),
    refetchInterval: (query) => (query.state.data?.some(isRepositoryIndexing) ? 3000 : false),
  });
}

/** GitHub utility, not scoped to a workspace. */
export function useGitHubBranchesMutation() {
  return useMutation({
    mutationFn: (gitUrl: string) => listGitHubBranchesApi(gitUrl),
  });
}

export function useCreateRepositoryMutation(workspaceId: number) {
  const invalidate = useInvalidateRepositories(workspaceId);
  return useMutation({
    mutationFn: (data: RepositoryCreateRequest) => createRepositoryApi(workspaceId, data),
    onSuccess: invalidate,
  });
}

export function useUpdateRepositoryMutation(workspaceId: number) {
  const invalidate = useInvalidateRepositories(workspaceId);
  return useMutation({
    mutationFn: ({ repositoryId, autoIndex }: { repositoryId: number; autoIndex: boolean }) =>
      updateRepositoryApi(repositoryId, { auto_index: autoIndex }),
    onSuccess: invalidate,
  });
}

export function useDeleteRepositoryMutation(workspaceId: number) {
  const invalidate = useInvalidateRepositories(workspaceId);
  return useMutation({
    mutationFn: (repositoryId: number) => deleteRepositoryApi(repositoryId),
    onSuccess: invalidate,
  });
}

export function useSyncRepositoryHeadMutation(workspaceId: number) {
  const invalidate = useInvalidateRepositories(workspaceId);
  return useMutation({
    mutationFn: (repositoryId: number) => syncRepositoryHeadApi(repositoryId),
    onSuccess: invalidate,
  });
}
