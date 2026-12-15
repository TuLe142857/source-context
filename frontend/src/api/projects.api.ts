import { http } from './http';
import type { ProjectCreateRequest, ProjectResponse, ProjectUpdateRequest } from './types/project';

export function listProjectsApi(repositoryId: number): Promise<ProjectResponse[]> {
  return http
    .get<ProjectResponse[]>(`/repositories/${repositoryId}/projects`)
    .then((res) => res.data);
}

/** 409 if the (path, language) pair exists, or while the repository is indexing. */
export function createProjectApi(
  repositoryId: number,
  data: ProjectCreateRequest
): Promise<ProjectResponse> {
  return http
    .post<ProjectResponse>(`/repositories/${repositoryId}/projects`, data)
    .then((res) => res.data);
}

/** Changing path or language resets the project to UNINDEXED. */
export function updateProjectApi(
  projectId: number,
  data: ProjectUpdateRequest
): Promise<ProjectResponse> {
  return http.patch<ProjectResponse>(`/projects/${projectId}`, data).then((res) => res.data);
}

export function deleteProjectApi(projectId: number): Promise<void> {
  return http.delete(`/projects/${projectId}`).then(() => undefined);
}
