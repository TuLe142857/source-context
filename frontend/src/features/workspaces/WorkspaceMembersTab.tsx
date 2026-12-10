import { MembersPanel } from '@/components/workspace/MembersPanel';
import { useWorkspaceMembersQuery } from '@/hooks/useWorkspaces';
import { TabQueryState } from './TabQueryState';
import { useWorkspaceOutlet } from './workspaceRoute';

/** `/workspaces/:id/members` (the panel itself is ported in Phase 4). */
export function WorkspaceMembersTab() {
  const { workspace } = useWorkspaceOutlet();
  const query = useWorkspaceMembersQuery(workspace.id);
  return (
    <TabQueryState query={query}>
      {(members) => (
        <MembersPanel workspaceId={workspace.id} ownerId={workspace.owner_id} members={members} />
      )}
    </TabQueryState>
  );
}
