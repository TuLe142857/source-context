import { useState } from 'react';
import {
  Download,
  Ellipsis,
  ExternalLink,
  Folder,
  GitBranch,
  Pencil,
  Plus,
  RefreshCw,
  Trash2,
} from 'lucide-react';
import { useTranslation } from 'react-i18next';
import type { ProjectResponse } from '@/api/types/project';
import type { RepositoryResponse } from '@/api/types/repository';
import { ConfirmDeleteDialog } from '@/components/patterns/ConfirmDeleteDialog';
import { StatusLabel } from '@/components/patterns/StatusLabel';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu';
import { IconButton } from '@/components/ui/icon-button';
import { Switch } from '@/components/ui/switch';
import { IndexErrorDialog } from '@/features/indexing/components/IndexErrorDialog';
import { useTriggerRepositoryIndexMutation } from '@/features/indexing/useIndexing';
import { formatProjectPath, formatRelativeTime } from '@/lib/format';
import { notify } from '@/lib/notify';
import { projectTone, repositoryTone } from '../status';
import { useDeleteProjectMutation } from '../useProjects';
import {
  useDeleteRepositoryMutation,
  useSyncRepositoryHeadMutation,
  useUpdateRepositoryMutation,
} from '../useRepositories';
import { ProjectDialog } from './ProjectDialog';

/** Browser URL of the repository, without the protocol for display. */
function displayUrl(gitUrl: string): string {
  return gitUrl.replace(/^https?:\/\//, '').replace(/\.git$/, '');
}

type ProjectDialogState = { mode: 'add' } | { mode: 'edit'; project: ProjectResponse } | null;

/**
 * One repository (= one tracked branch) and its projects (DESIGN.md §6 Repository card).
 */
export function RepositoryCard({ repository }: { repository: RepositoryResponse }) {
  const { t } = useTranslation('repository');
  const workspaceId = repository.workspace_id;
  const update = useUpdateRepositoryMutation(workspaceId);
  const sync = useSyncRepositoryHeadMutation(workspaceId);
  const index = useTriggerRepositoryIndexMutation(workspaceId);
  const removeRepository = useDeleteRepositoryMutation(workspaceId);
  const removeProject = useDeleteProjectMutation(workspaceId);

  const [projectDialog, setProjectDialog] = useState<ProjectDialogState>(null);
  const [deletingProject, setDeletingProject] = useState<ProjectResponse | null>(null);
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [errorOpen, setErrorOpen] = useState(false);

  const projects = repository.projects ?? [];
  const status = repository.index_status;
  const job = repository.latest_job ?? null;
  const indexing = status === 'INDEXING';
  const label = `${repository.name} · ${repository.branch_name}`;
  const shortSha = repository.head_commit_sha.slice(0, 7);

  const startIndex = (force: boolean) =>
    index.mutate(
      { repositoryId: repository.id, force },
      {
        onSuccess: () => notify.success(t('card.indexStarted'), label),
        onError: (error) => notify.error(error),
      }
    );

  const fetchLatest = () =>
    sync.mutate(repository.id, {
      onSuccess: (updated) =>
        updated.head_commit_sha === repository.head_commit_sha
          ? notify.info(
              t('card.noNewCommits'),
              t('card.noNewCommitsBody', { branch: repository.branch_name })
            )
          : notify.success(
              t('card.headUpdated'),
              t('card.headUpdatedBody', {
                branch: repository.branch_name,
                sha: updated.head_commit_sha.slice(0, 7),
              })
            ),
      onError: (error) => notify.error(error),
    });

  const toggleAuto = (autoIndex: boolean) =>
    update.mutate(
      { repositoryId: repository.id, autoIndex },
      {
        onSuccess: () => notify.success(autoIndex ? t('card.autoOn') : t('card.autoOff'), label),
        onError: (error) => notify.error(error),
      }
    );

  let indexButton;
  if (indexing) {
    indexButton = (
      <Button size="sm" disabled>
        <RefreshCw aria-hidden className="animate-spin" />
        {t('card.running')}
      </Button>
    );
  } else if (projects.length === 0) {
    indexButton = (
      <Button size="sm" disabled title={t('card.needProject')}>
        <RefreshCw aria-hidden />
        {t('card.index')}
      </Button>
    );
  } else if (status === 'UNINDEXED' || status === 'OUTDATED') {
    indexButton = (
      <Button
        size="sm"
        variant="primary"
        onClick={() => startIndex(false)}
        disabled={index.isPending}
      >
        <RefreshCw aria-hidden />
        {t('card.index')}
      </Button>
    );
  } else {
    indexButton = (
      <Button size="sm" onClick={() => startIndex(true)} disabled={index.isPending}>
        <RefreshCw aria-hidden />
        {status === 'FAILED' ? t('card.retry') : t('card.reindex')}
      </Button>
    );
  }

  return (
    <article aria-label={label} className="rounded-card border bg-surface">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-3 rounded-t-card border-b bg-surface-header px-4 py-3.5">
        <div className="flex min-w-0 flex-[1_1_380px] flex-col gap-1">
          <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
            <h3 className="font-semibold">{repository.name}</h3>
            <span className="truncate text-small text-muted">{displayUrl(repository.git_url)}</span>
          </div>
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
            <span className="inline-flex items-center gap-1.5">
              <GitBranch aria-hidden className="size-3.5 text-muted" />
              <span className="font-medium">{repository.branch_name}</span>
            </span>
            <span className="font-mono text-muted">{shortSha}</span>
            <Badge tone={repositoryTone[status]}>
              {t(`status.${status}`)}
              {indexing && job ? ` · ${job.progress_pct}%` : ''}
            </Badge>
            {status === 'INDEXED' && job && (
              <span className="text-small text-muted">{formatRelativeTime(job.updated_at)}</span>
            )}
            {status === 'OUTDATED' && (
              <span className="text-small text-muted">{t('card.behind')}</span>
            )}
            {status === 'FAILED' && job && (
              <button
                type="button"
                onClick={() => setErrorOpen(true)}
                className="cursor-pointer text-small underline underline-offset-3 hover:text-accent"
              >
                {t('card.viewError')}
              </button>
            )}
          </div>
        </div>
        <div className="flex items-center gap-2">
          <label
            title={t('card.autoIndexHint')}
            className="mr-1 inline-flex items-center gap-2 text-small text-muted"
          >
            {t('card.autoIndex')}
            <Switch
              checked={repository.auto_index}
              onCheckedChange={toggleAuto}
              disabled={update.isPending}
              aria-label={t('card.autoIndex')}
            />
          </label>
          {indexButton}
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <IconButton aria-label={t('card.actions', { name: label })}>
                <Ellipsis />
              </IconButton>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end" className="w-64">
              <DropdownMenuItem onSelect={fetchLatest} disabled={sync.isPending}>
                <Download aria-hidden />
                <span className="flex flex-col">
                  <span>{t('card.fetch')}</span>
                  <span className="text-small text-muted">{t('card.fetchHint')}</span>
                </span>
              </DropdownMenuItem>
              <DropdownMenuItem asChild>
                <a href={repository.git_url} target="_blank" rel="noreferrer">
                  <ExternalLink aria-hidden />
                  {t('card.openGitHub')}
                </a>
              </DropdownMenuItem>
              <DropdownMenuSeparator />
              <DropdownMenuItem variant="danger" onSelect={() => setDeleteOpen(true)}>
                <Trash2 aria-hidden />
                {t('card.delete')}
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        </div>
      </div>

      {indexing && job && (
        <div aria-hidden className="h-0.5 bg-subtle">
          <div
            className="h-full bg-accent transition-[width]"
            style={{ width: `${job.progress_pct}%` }}
          />
        </div>
      )}

      <ul aria-label={t('card.projects')} className="flex flex-col p-1.5">
        {projects.length === 0 && (
          <li className="px-4 py-2.5 text-muted">{t('card.noProjects')}</li>
        )}
        {projects.map((project) => {
          const path = formatProjectPath(project.path);
          return (
            <li
              key={project.id}
              className="flex min-h-10 flex-wrap items-center gap-x-3 rounded-control pr-3 pl-4 hover:bg-subtle"
            >
              <Folder aria-hidden className="size-[15px] flex-none text-muted" />
              <span className="font-medium">{path}</span>
              <span className="text-small text-muted">{project.language}</span>
              <span className="ml-auto inline-flex items-center gap-1.5 text-small text-muted">
                {indexing ? (
                  <StatusLabel tone="accent">{t('projectStatus.INDEXING')}</StatusLabel>
                ) : (
                  <StatusLabel tone={projectTone[project.index_status]}>
                    {t(`projectStatus.${project.index_status}`)}
                  </StatusLabel>
                )}
                {project.index_status === 'OUTDATED' && project.indexed_commit_sha && (
                  <span>
                    · {t('card.indexedAt', { sha: project.indexed_commit_sha.slice(0, 7) })}
                  </span>
                )}
              </span>
              <span className="flex">
                <IconButton
                  aria-label={t('card.editProject', { path })}
                  onClick={() => setProjectDialog({ mode: 'edit', project })}
                >
                  <Pencil />
                </IconButton>
                <IconButton
                  aria-label={t('card.deleteProject', { path })}
                  onClick={() => setDeletingProject(project)}
                >
                  <Trash2 />
                </IconButton>
              </span>
            </li>
          );
        })}
        <li>
          <button
            type="button"
            onClick={() => setProjectDialog({ mode: 'add' })}
            className="flex min-h-10 w-full cursor-pointer items-center gap-3 rounded-control pr-3 pl-4 text-muted hover:bg-subtle hover:text-fg"
          >
            <Plus aria-hidden className="size-[15px]" />
            {t('card.addProject')}
          </button>
        </li>
      </ul>

      {projectDialog && (
        <ProjectDialog
          key={projectDialog.mode === 'edit' ? projectDialog.project.id : 'add'}
          repository={repository}
          project={projectDialog.mode === 'edit' ? projectDialog.project : undefined}
          open
          onOpenChange={(open) => !open && setProjectDialog(null)}
        />
      )}

      <ConfirmDeleteDialog
        open={deletingProject !== null}
        onOpenChange={(open) => !open && setDeletingProject(null)}
        title={t('project.deleteTitle', {
          path: deletingProject ? formatProjectPath(deletingProject.path) : '',
        })}
        description={t('project.deleteDescription', { repository: label })}
        confirmLabel={t('project.deleteSubmit')}
        pending={removeProject.isPending}
        onConfirm={() =>
          deletingProject &&
          removeProject.mutate(deletingProject.id, {
            onSuccess: () => {
              notify.success(t('project.deleted'), formatProjectPath(deletingProject.path));
              setDeletingProject(null);
            },
            onError: (error) => notify.error(error),
          })
        }
      />

      <ConfirmDeleteDialog
        open={deleteOpen}
        onOpenChange={setDeleteOpen}
        title={t('delete.title')}
        description={t('delete.description', {
          name: repository.name,
          branch: repository.branch_name,
          count: projects.length,
        })}
        confirmLabel={t('delete.submit')}
        pending={removeRepository.isPending}
        onConfirm={() =>
          removeRepository.mutate(repository.id, {
            onSuccess: () => {
              notify.success(t('delete.done'), label);
              setDeleteOpen(false);
            },
            onError: (error) => notify.error(error),
          })
        }
      />

      <IndexErrorDialog
        job={errorOpen ? job : null}
        repository={repository}
        onOpenChange={setErrorOpen}
      />
    </article>
  );
}
