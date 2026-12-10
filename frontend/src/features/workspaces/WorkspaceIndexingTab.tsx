import { IndexingPanel } from '@/components/workspace/IndexingPanel';
import { useRepositoriesQuery } from '@/hooks/useRepositories';
import { TabQueryState } from './TabQueryState';
import { useWorkspaceOutlet } from './workspaceRoute';

/** `/workspaces/:id/indexing` (the panel itself is ported in Phase 4). */
export function WorkspaceIndexingTab() {
  const { workspace } = useWorkspaceOutlet();
  const query = useRepositoriesQuery(workspace.id);
  return (
    <TabQueryState query={query}>
      {(repositories) => <IndexingPanel workspaceId={workspace.id} repositories={repositories} />}
    </TabQueryState>
  );
}
