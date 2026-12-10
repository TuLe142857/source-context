import { RepositoriesPanel } from '@/components/workspace/RepositoriesPanel';
import { useRepositoriesQuery } from '@/hooks/useRepositories';
import { TabQueryState } from './TabQueryState';
import { useWorkspaceOutlet } from './workspaceRoute';

/** `/workspaces/:id/repositories` (the panel itself is ported in Phase 4). */
export function WorkspaceRepositoriesTab() {
  const { workspace } = useWorkspaceOutlet();
  const query = useRepositoriesQuery(workspace.id);
  return (
    <TabQueryState query={query}>
      {(repositories) => <RepositoriesPanel workspace={workspace} repositories={repositories} />}
    </TabQueryState>
  );
}
