import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { Loader2, Search } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import type { RemoteBranchesResponse, RepositoryResponse } from '@/api/types/repository';
import { FormError } from '@/components/patterns/FormError';
import { FormField } from '@/components/patterns/FormField';
import { GitHubIcon } from '@/components/patterns/GitHubIcon';
import { Button } from '@/components/ui/button';
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { Pill } from '@/components/ui/pill';
import { isClientError } from '@/lib/apiError';
import { notify } from '@/lib/notify';
import { useErrorMessage } from '@/lib/useErrorMessage';
import { cn } from '@/lib/utils';
import { repositoryUrlSchema, type RepositoryUrlValues } from '../schemas';
import { useCreateRepositoryMutation, useGitHubBranchesMutation } from '../useRepositories';

function StepBars({ step }: { step: 1 | 2 }) {
  return (
    <div aria-hidden className="flex gap-1">
      <span className="h-0.75 flex-1 rounded-full bg-fg" />
      <span className={cn('h-0.75 flex-1 rounded-full', step === 2 ? 'bg-fg' : 'bg-border')} />
    </div>
  );
}

function UrlStep({ onLoaded }: { onLoaded: (remote: RemoteBranchesResponse) => void }) {
  const { t } = useTranslation('repository');
  const { t: tc } = useTranslation();
  const errorMessage = useErrorMessage();
  const branches = useGitHubBranchesMutation();
  const form = useForm<RepositoryUrlValues>({
    resolver: zodResolver(repositoryUrlSchema),
    defaultValues: { git_url: '' },
  });
  const onSubmit = form.handleSubmit(({ git_url }) =>
    branches.mutate(git_url, { onSuccess: onLoaded })
  );
  const urlError = isClientError(branches.error) ? errorMessage(branches.error) : undefined;

  return (
    <form noValidate onSubmit={onSubmit} className="flex flex-col gap-4">
      <FormField
        label={t('add.url')}
        hint={t('add.urlHint')}
        error={form.formState.errors.git_url?.message ?? urlError}
      >
        {(control) => (
          <Input
            {...control}
            type="url"
            autoComplete="off"
            placeholder="https://github.com/owner/repo"
            {...form.register('git_url')}
          />
        )}
      </FormField>
      <FormError>
        {branches.isError && !urlError
          ? `${t('add.branchesFailed')}: ${errorMessage(branches.error)}`
          : null}
      </FormError>
      <DialogFooter>
        <DialogClose asChild>
          <Button>{tc('actions.cancel')}</Button>
        </DialogClose>
        <Button type="submit" variant="primary" disabled={branches.isPending}>
          {branches.isPending && <Loader2 aria-hidden className="animate-spin" />}
          {t('add.continue')}
        </Button>
      </DialogFooter>
    </form>
  );
}

function BranchStep({
  remote,
  workspaceId,
  tracked,
  onBack,
  onDone,
}: {
  remote: RemoteBranchesResponse;
  workspaceId: number;
  tracked: readonly RepositoryResponse[];
  onBack: () => void;
  onDone: () => void;
}) {
  const { t } = useTranslation('repository');
  const errorMessage = useErrorMessage();
  const create = useCreateRepositoryMutation(workspaceId);
  const [search, setSearch] = useState('');
  const isTracked = (branch: string) =>
    tracked.some(
      (repository) =>
        repository.branch_name === branch &&
        repository.git_url.replace(/\.git$/, '').toLowerCase() ===
          remote.git_url.replace(/\.git$/, '').toLowerCase()
    );
  const firstFree = remote.branches.find((branch) => !isTracked(branch)) ?? '';
  const [branch, setBranch] = useState(
    remote.default_branch && !isTracked(remote.default_branch) ? remote.default_branch : firstFree
  );
  const [showPickError, setShowPickError] = useState(false);
  const needle = search.trim().toLowerCase();
  const visible = remote.branches.filter((name) => name.toLowerCase().includes(needle));

  const submit = () => {
    if (!branch) {
      setShowPickError(true);
      return;
    }
    create.mutate(
      { git_url: remote.git_url, branch_name: branch, auto_index: false, index_now: false },
      {
        onSuccess: (repository) => {
          notify.success(t('add.done'), `${repository.name} · ${repository.branch_name}`);
          onDone();
        },
      }
    );
  };

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center gap-2.5 rounded-table border px-3 py-2.5">
        <GitHubIcon className="flex-none text-muted" />
        <div className="min-w-0 flex-auto">
          <div className="truncate font-semibold">
            {remote.owner}/{remote.repo_name}
          </div>
          <div className="truncate text-small text-muted">
            {remote.git_url.replace(/^https?:\/\//, '')}
          </div>
        </div>
        <button
          type="button"
          onClick={onBack}
          className="cursor-pointer text-small text-muted underline underline-offset-3 hover:text-fg"
        >
          {t('add.change')}
        </button>
      </div>
      <fieldset className="flex flex-col gap-1.5">
        <legend className="mb-1.5 font-medium">{t('add.branch')}</legend>
        <div className="overflow-hidden rounded-table border">
          <div className="relative">
            <Search
              aria-hidden
              className="pointer-events-none absolute top-1/2 left-3 size-3.5 -translate-y-1/2 text-muted"
            />
            <input
              type="search"
              aria-label={t('add.search')}
              placeholder={t('add.search')}
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              className="h-9 w-full bg-surface pr-3 pl-8.5 outline-none placeholder:text-muted"
            />
          </div>
          <div className="max-h-56 overflow-y-auto">
            {visible.length === 0 && (
              <p className="border-t px-3 py-2.5 text-muted">{t('add.noBranch')}</p>
            )}
            {visible.map((name) => {
              const taken = isTracked(name);
              const checked = branch === name;
              return (
                <label
                  key={name}
                  className={cn(
                    'flex items-center gap-2.5 border-t px-3 py-2.25',
                    taken ? 'cursor-not-allowed text-muted' : 'cursor-pointer',
                    checked && 'bg-subtle'
                  )}
                >
                  <input
                    type="radio"
                    name="branch"
                    value={name}
                    checked={checked}
                    disabled={taken}
                    onChange={() => {
                      setBranch(name);
                      setShowPickError(false);
                    }}
                    className="m-0 accent-fg"
                  />
                  <span className={cn('truncate', checked && 'font-semibold')}>{name}</span>
                  <span className="ml-auto flex gap-1.5">
                    {name === remote.default_branch && <Pill>{t('add.default')}</Pill>}
                    {taken && <Pill>{t('add.added')}</Pill>}
                  </span>
                </label>
              );
            })}
          </div>
        </div>
        <p className="text-small text-muted">
          {t('add.branchCount', { count: remote.branches.length })}
        </p>
        {showPickError && <p className="text-small text-err">{t('add.pickBranch')}</p>}
      </fieldset>
      <FormError>{create.isError ? errorMessage(create.error) : null}</FormError>
      <DialogFooter>
        <Button onClick={onBack}>{t('add.back')}</Button>
        <Button variant="primary" onClick={submit} disabled={create.isPending}>
          {t('add.submit')}
        </Button>
      </DialogFooter>
    </div>
  );
}

/**
 * Add repository in two steps (canvas: Dialogs · Add repository 1 and 2): GitHub URL, then the
 * branch to track. A branch already tracked in the workspace cannot be picked again.
 */
export function AddRepositoryDialog({
  workspaceId,
  tracked,
  open,
  onOpenChange,
}: {
  workspaceId: number;
  tracked: readonly RepositoryResponse[];
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const { t } = useTranslation('repository');
  const [remote, setRemote] = useState<RemoteBranchesResponse | null>(null);

  const changeOpen = (next: boolean) => {
    if (!next) setRemote(null);
    onOpenChange(next);
  };

  return (
    <Dialog open={open} onOpenChange={changeOpen}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t('add.title')}</DialogTitle>
          <DialogDescription>
            {remote ? t('add.branchSubtitle') : t('add.urlSubtitle')}
          </DialogDescription>
        </DialogHeader>
        <StepBars step={remote ? 2 : 1} />
        {remote ? (
          <BranchStep
            remote={remote}
            workspaceId={workspaceId}
            tracked={tracked}
            onBack={() => setRemote(null)}
            onDone={() => changeOpen(false)}
          />
        ) : (
          <UrlStep onLoaded={setRemote} />
        )}
      </DialogContent>
    </Dialog>
  );
}
