import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  addWorkspaceMemberApi,
  createWorkspaceApi,
  deleteWorkspaceApi,
  getWorkspaceApi,
  listWorkspaceMembersApi,
  listWorkspacesApi,
  removeMemberApi,
} from '@/api/workspaces.api';
import type { AddMemberRequest, CreateWorkspaceRequest } from '@/api/types/workspace';

const WORKSPACES_KEY = ['workspaces'] as const;
const workspaceKey = (workspaceId: number) => ['workspaces', workspaceId] as const;
const workspaceMembersKey = (workspaceId: number) =>
  ['workspaces', workspaceId, 'members'] as const;

export function useWorkspacesQuery() {
  return useQuery({ queryKey: WORKSPACES_KEY, queryFn: () => listWorkspacesApi() });
}

export function useWorkspaceQuery(workspaceId: number) {
  return useQuery({
    queryKey: workspaceKey(workspaceId),
    queryFn: () => getWorkspaceApi(workspaceId),
    enabled: Number.isFinite(workspaceId),
  });
}

export function useWorkspaceMembersQuery(workspaceId: number) {
  return useQuery({
    queryKey: workspaceMembersKey(workspaceId),
    queryFn: () => listWorkspaceMembersApi(workspaceId),
    enabled: Number.isFinite(workspaceId),
  });
}

export function useCreateWorkspaceMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (data: CreateWorkspaceRequest) => createWorkspaceApi(data),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: WORKSPACES_KEY });
    },
  });
}

export function useDeleteWorkspaceMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (workspaceId: number) => deleteWorkspaceApi(workspaceId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: WORKSPACES_KEY });
    },
  });
}

export function useAddMemberMutation(workspaceId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (data: AddMemberRequest) => addWorkspaceMemberApi(workspaceId, data),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: workspaceMembersKey(workspaceId) });
    },
  });
}

/** Promoted to real — DELETE /workspaces/{id}/members/{userId} now exists. */
export function useRemoveMemberMutation(workspaceId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (userId: number) => removeMemberApi(workspaceId, userId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: workspaceMembersKey(workspaceId) });
    },
  });
}
