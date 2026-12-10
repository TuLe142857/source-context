import { useState } from 'react';
import { Plus, Settings, CheckCircle2 } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { RepositoryItem } from './RepositoryItem';
import { AddRepositoryDialog } from './AddRepositoryDialog';
import { toast } from 'sonner';
import { useCurrentUser } from '@/features/auth/useCurrentUser';
import { useGitHubInstallationQuery } from '@/hooks/useGitHub';
import type { RepositoryResponse } from '@/api/types/repository';
import type { WorkspaceResponse } from '@/api/types/workspace';

function GithubIcon(props: React.SVGProps<SVGSVGElement>) {
  return (
    <svg
      viewBox="0 0 24 24"
      width="24"
      height="24"
      stroke="currentColor"
      strokeWidth="2"
      fill="none"
      strokeLinecap="round"
      strokeLinejoin="round"
      {...props}
    >
      <path d="M9 19c-5 1.5-5-2.5-7-3m14 6v-3.87a3.37 3.37 0 0 0-.94-2.61c3.14-.35 6.44-1.54 6.44-7A5.44 5.44 0 0 0 20 4.77 5.07 5.07 0 0 0 19.91 1S18.73.65 16 2.48a13.38 13.38 0 0 0-7 0C6.27.65 5.09 1 5.09 1A5.07 5.07 0 0 0 5 4.77a5.44 5.44 0 0 0-1.5 3.78c0 5.42 3.3 6.61 6.44 7A3.37 3.37 0 0 0 9 18.13V22" />
    </svg>
  );
}

export function RepositoriesPanel({
  workspace,
  repositories,
}: {
  workspace: WorkspaceResponse;
  repositories: RepositoryResponse[];
}) {
  const user = useCurrentUser();
  const [addOpen, setAddOpen] = useState(false);
  const installationQuery = useGitHubInstallationQuery(workspace.id);
  const githubApp = installationQuery.data;
  const isConnected = !!user?.github_installation_id;

  const handleConnectApp = () => {
    if (!githubApp) {
      toast.error('Chưa lấy được thông tin GitHub App từ server. Vui lòng thử lại.');
      return;
    }
    window.open(githubApp.installation_url, '_blank');
  };

  const handleManageApp = () => {
    if (user?.github_installation_id) {
      const manageUrl = `https://github.com/settings/installations/${user.github_installation_id}`;
      window.open(manageUrl, '_blank');
    }
  };

  return (
    <div className="space-y-6">
      {/* GitHub App Integration Card */}
      <div className="glass-panel rounded-2xl p-6 border flex flex-col md:flex-row items-start md:items-center justify-between gap-4 bg-muted/20">
        <div className="flex items-start gap-4">
          <div className="p-3 bg-muted rounded-xl border flex items-center justify-center">
            <GithubIcon className="w-6 h-6 text-foreground" />
          </div>
          <div>
            <h4 className="font-semibold text-foreground flex items-center gap-2">
              GitHub App Integration
              {githubApp && (
                <span className="text-xs font-mono font-normal text-muted-foreground">{githubApp.app_name}</span>
              )}
              {isConnected && (
                <span className="inline-flex items-center gap-1 text-xs px-2 py-0.5 rounded-full bg-emerald-500/10 text-emerald-500 font-medium">
                  <CheckCircle2 className="w-3 h-3" /> Đã kết nối{user?.github_username ? ` (@${user.github_username})` : ''}
                </span>
              )}
            </h4>
            <p className="text-sm text-muted-foreground mt-1 max-w-2xl font-normal leading-relaxed">
              {isConnected
                ? `Tài khoản của bạn đã được liên kết với GitHub App (ID: ${user?.github_installation_id}${user?.github_username ? `, GitHub: @${user.github_username}` : ''}). Các repository được cấp quyền cho App (kể cả private) có thể thêm vào workspace bằng nút "Thêm repository".`
                : 'Kết nối tài khoản của bạn với GitHub App để thêm repository private và nhận sự kiện push (dùng cho tự động index). Cài App không tự thêm repository: bạn tự chọn repository và branch cần theo dõi.'}
            </p>
          </div>
        </div>
        <div className="flex shrink-0 gap-3 w-full md:w-auto">
          {isConnected ? (
            <Button variant="secondary" size="sm" className="w-full md:w-auto gap-2" onClick={handleManageApp}>
              <Settings className="w-4 h-4" /> Quản lý quyền
            </Button>
          ) : (
            <Button variant="primary"
              size="sm"
              className="w-full md:w-auto gap-2"
              onClick={handleConnectApp}
              disabled={!githubApp}
              title={installationQuery.isError ? 'Không lấy được thông tin GitHub App' : undefined}
            >
              <GithubIcon className="w-4 h-4" /> Cài đặt & Kết nối
            </Button>
          )}
        </div>
      </div>

      <div className="flex items-center justify-between">
        <div>
          <h3 className="font-semibold text-foreground">Repositories ({repositories.length})</h3>
          <p className="text-xs text-muted-foreground mt-1">Mỗi repository là một branch được theo dõi.</p>
        </div>
        <Button variant="primary" size="sm" onClick={() => setAddOpen(true)} className="gap-2">
          <Plus className="w-4 h-4" /> Thêm repository
        </Button>
      </div>

      {repositories.length > 0 ? (
        <div className="space-y-4">
          {repositories.map((repo) => (
            <RepositoryItem key={repo.id} workspaceId={workspace.id} repository={repo} />
          ))}
        </div>
      ) : (
        <div className="glass-panel rounded-2xl p-10 text-center border">
          <p className="text-sm text-muted-foreground">
            Chưa có repository nào. Bấm "Thêm repository" để chọn một branch trên GitHub và cấu hình sub-project.
          </p>
        </div>
      )}

      <AddRepositoryDialog workspaceId={workspace.id} open={addOpen} onOpenChange={setAddOpen} />
    </div>
  );
}
