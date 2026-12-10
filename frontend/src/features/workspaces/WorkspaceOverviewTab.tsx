import { OverviewPanel } from '@/components/workspace/OverviewPanel';
import { useWorkspaceOutlet } from './workspaceRoute';

/** `/workspaces/:id/overview` (the panel itself is ported in Phase 4). */
export function WorkspaceOverviewTab() {
  const { workspace } = useWorkspaceOutlet();
  return <OverviewPanel workspace={workspace} />;
}
