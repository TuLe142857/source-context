import { useState } from 'react';
import { toast } from 'sonner';
import { GitBranch, GitFork, Loader2, Play, Plus, RefreshCw, Trash2 } from 'lucide-react';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog';
import { IndexingStatusBadge } from './IndexingStatusBadge';
import { ProjectItem } from './ProjectItem';
import { AddProjectDialog } from './AddProjectDialog';
import {
  isRepositoryIndexing,
  useDeleteRepositoryMutation,
  useSyncRepositoryHeadMutation,
  useUpdateRepositoryMutation,
} from '@/hooks/useRepositories';
import { useTriggerRepositoryIndexMutation } from '@/hooks/useIndexing';
import { ApiError, ErrorCode } from '@/api/types/common';
import type { RepositoryResponse } from '@/api/types/repository';
import { getErrorMessage } from '@/lib/errors';

const shortSha = (sha: string) => sha.slice(0, 12);

/** One tracked branch of a GitHub repository, with its projects and indexing state. */
export function RepositoryItem({
  workspaceId,
  repository,
}: {
  workspaceId: number;
  repository: RepositoryResponse;
}) {
  const deleteMutation = useDeleteRepositoryMutation(workspaceId);
  const updateMutation = useUpdateRepositoryMutation(workspaceId);
  const syncMutation = useSyncRepositoryHeadMutation(workspaceId);
  const indexMutation = useTriggerRepositoryIndexMutation(workspaceId);

  const [confirmOpen, setConfirmOpen] = useState(false);
  const [addProjectOpen, setAddProjectOpen] = useState(false);

  const label = `${repository.name} @ ${repository.branch_name}`;
  const indexing = isRepositoryIndexing(repository);
  const job = repository.latest_job;
  const projects = repository.projects ?? [];
  const hasProjects = projects.length > 0;

  const handleIndex = (force = false) => {
    indexMutation.mutate(
      { repositoryId: repository.id, force },
      {
        onSuccess: (started) =>
          toast.success(`Đã bắt đầu index ${label} tại commit ${shortSha(started.commit_sha)}.`),
        onError: (err) => {
          if (err instanceof ApiError && err.code === ErrorCode.ACTION_ALREADY_PERFORMED) {
            toast.info('Commit mới nhất đã được index.', {
              action: { label: 'Index lại', onClick: () => handleIndex(true) },
            });
            return;
          }
          toast.error(getErrorMessage(err));
        },
      }
    );
  };

  const handleSync = () => {
    syncMutation.mutate(repository.id, {
      onSuccess: (synced) =>
        synced.head_commit_sha === repository.head_commit_sha
          ? toast.info(`Branch "${repository.branch_name}" không có commit mới.`)
          : toast.success(`Head mới của "${repository.branch_name}": ${shortSha(synced.head_commit_sha)}.`),
      onError: (err) => toast.error(getErrorMessage(err)),
    });
  };

  const handleAutoIndexChange = (autoIndex: boolean) => {
    updateMutation.mutate(
      { repositoryId: repository.id, autoIndex },
      { onError: (err) => toast.error(getErrorMessage(err)) }
    );
  };

  const handleDelete = () => {
    deleteMutation.mutate(repository.id, {
      onSuccess: () => {
        toast.success(`Đã xoá ${label}.`);
        setConfirmOpen(false);
      },
      onError: (err) => toast.error(getErrorMessage(err)),
    });
  };

  return (
    <div className="glass-card rounded-2xl border p-4 space-y-4">
      <div className="flex items-start justify-between gap-3 flex-wrap">
        <div className="flex items-start gap-3 min-w-0">
          <div className="p-2 rounded-lg bg-cyan-500/15 border border-cyan-500/30 shrink-0">
            <GitFork className="w-4 h-4 text-cyan-400" />
          </div>
          <div className="min-w-0 space-y-1">
            <div className="flex items-center gap-2 flex-wrap">
              <h4 className="font-semibold text-foreground truncate">{repository.name}</h4>
              <Badge className="gap-1 font-mono text-xs">
                <GitBranch className="w-3 h-3 text-indigo-400" />
                {repository.branch_name}
              </Badge>
              <IndexingStatusBadge status={repository.index_status} />
            </div>
            <p className="text-xs text-muted-foreground truncate font-mono">
              {repository.git_url}
              <span title={repository.head_commit_sha}> @{shortSha(repository.head_commit_sha)}</span>
            </p>
          </div>
        </div>
        <div className="flex items-center gap-1 shrink-0">
          <Button
            variant="ghost"
            size="icon"
            title={hasProjects ? 'Index commit mới nhất' : 'Thêm sub-project trước khi index'}
            onClick={() => handleIndex()}
            disabled={indexing || !hasProjects || indexMutation.isPending}
          >
            {indexMutation.isPending ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin" />
            ) : (
              <Play className="w-3.5 h-3.5" />
            )}
          </Button>
          <Button
            variant="ghost"
            size="icon"
            title="Lấy commit mới nhất từ GitHub"
            onClick={handleSync}
            disabled={syncMutation.isPending}
          >
            <RefreshCw className={`w-3.5 h-3.5 ${syncMutation.isPending ? 'animate-spin' : ''}`} />
          </Button>
          <Button variant="ghost" size="icon" title="Xoá repository" onClick={() => setConfirmOpen(true)}>
            <Trash2 className="w-3.5 h-3.5 text-destructive" />
          </Button>
        </div>
      </div>

      <div className="flex items-center justify-between gap-3 flex-wrap text-xs">
        <label className="flex items-center gap-2 text-muted-foreground cursor-pointer">
          <input
            type="checkbox"
            checked={repository.auto_index}
            disabled={updateMutation.isPending}
            onChange={(e) => handleAutoIndexChange(e.target.checked)}
            className="accent-primary"
          />
          Tự động index khi có push mới
        </label>
        {job?.status === 'PROCESSING' && (
          <span className="text-sky-400">
            Đang index commit {shortSha(job.commit_sha)} · {job.progress_pct}%
          </span>
        )}
      </div>

      {job?.status === 'FAILED' && job.error_message && (
        <p
          className="text-xs text-destructive bg-destructive/5 border border-destructive/20 rounded-lg px-3 py-2 line-clamp-3"
          title={job.error_message}
        >
          Lỗi khi index commit {shortSha(job.commit_sha)}: {job.error_message}
        </p>
      )}

      <div className="space-y-2">
        {hasProjects ? (
          projects.map((project) => (
            <ProjectItem key={project.id} workspaceId={workspaceId} project={project} />
          ))
        ) : (
          <p className="text-xs text-muted-foreground">Chưa có sub-project nào được cấu hình.</p>
        )}
        <Button variant="secondary" size="sm" onClick={() => setAddProjectOpen(true)} disabled={indexing}>
          <Plus className="w-3.5 h-3.5" /> Thêm sub-project
        </Button>
      </div>

      <AddProjectDialog
        workspaceId={workspaceId}
        repositoryId={repository.id}
        open={addProjectOpen}
        onOpenChange={setAddProjectOpen}
      />

      <AlertDialog open={confirmOpen} onOpenChange={setConfirmOpen}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Xoá {label}?</AlertDialogTitle>
            <AlertDialogDescription>
              Toàn bộ sub-project và lịch sử index của branch này trong workspace cũng sẽ bị xoá. Hành động
              này không thể hoàn tác.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Huỷ</AlertDialogCancel>
            <AlertDialogAction onClick={handleDelete} disabled={deleteMutation.isPending}>
              Xoá
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}
