import { Skeleton } from '@/components/ui/skeleton';
import { useWorkspaceQuery } from '@/features/workspaces/useWorkspaces';

/** Breadcrumb label: the workspace name from the shared query cache. */
export function WorkspaceName({ id }: { id: number }) {
  const { data } = useWorkspaceQuery(id);
  return data ? data.workspace_name : <Skeleton className="inline-block w-24 align-middle" />;
}
