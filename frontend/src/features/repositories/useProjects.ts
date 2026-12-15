import { useMutation } from '@tanstack/react-query';
import { createProjectApi, deleteProjectApi, updateProjectApi } from '@/api/projects.api';
import type { ProjectCreateRequest, ProjectUpdateRequest } from '@/api/types/project';
import { useInvalidateRepositories } from './useRepositories';

/** Projects are listed inside each repository, so mutations refresh the workspace's repositories. */
export function useCreateProjectMutation(workspaceId: number) {
  const invalidate = useInvalidateRepositories(workspaceId);
  return useMutation({
    mutationFn: ({ repositoryId, data }: { repositoryId: number; data: ProjectCreateRequest }) =>
      createProjectApi(repositoryId, data),
    onSuccess: invalidate,
  });
}

export function useUpdateProjectMutation(workspaceId: number) {
  const invalidate = useInvalidateRepositories(workspaceId);
  return useMutation({
    mutationFn: ({ projectId, data }: { projectId: number; data: ProjectUpdateRequest }) =>
      updateProjectApi(projectId, data),
    onSuccess: invalidate,
  });
}

export function useDeleteProjectMutation(workspaceId: number) {
  const invalidate = useInvalidateRepositories(workspaceId);
  return useMutation({
    mutationFn: (projectId: number) => deleteProjectApi(projectId),
    onSuccess: invalidate,
  });
}
