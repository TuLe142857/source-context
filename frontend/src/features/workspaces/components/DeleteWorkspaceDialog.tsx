import { useState } from 'react';
import { Trash2 } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import type { WorkspaceResponse } from '@/api/types/workspace';
import { FormError } from '@/components/patterns/FormError';
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { notify } from '@/lib/notify';
import { useErrorMessage } from '@/lib/useErrorMessage';
import { useDeleteWorkspaceMutation } from '../useWorkspaces';

/** Delete a workspace (canvas: Dialogs · Delete workspace): enabled only once the name is typed. */
export function DeleteWorkspaceDialog({
  workspace,
  repositoryCount,
  open,
  onOpenChange,
}: {
  workspace: WorkspaceResponse;
  repositoryCount: number;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const { t } = useTranslation('workspace');
  const { t: tc } = useTranslation();
  const errorMessage = useErrorMessage();
  const navigate = useNavigate();
  const remove = useDeleteWorkspaceMutation();
  const [typed, setTyped] = useState('');
  const matches = typed.trim() === workspace.workspace_name;

  const changeOpen = (next: boolean) => {
    if (!next) {
      setTyped('');
      remove.reset();
    }
    onOpenChange(next);
  };

  const onDelete = () =>
    remove.mutate(workspace.id, {
      onSuccess: () => {
        notify.success(t('delete.deleted'), workspace.workspace_name);
        void navigate('/workspaces', { replace: true });
      },
    });

  return (
    <AlertDialog open={open} onOpenChange={changeOpen}>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>
            {t('delete.title', { name: workspace.workspace_name })}
          </AlertDialogTitle>
          <AlertDialogDescription asChild>
            <p className="rounded-table border border-err px-3.5 py-3 text-err">
              {t('delete.warning', { count: repositoryCount })}
            </p>
          </AlertDialogDescription>
        </AlertDialogHeader>
        <div className="flex flex-col gap-1.5">
          <label htmlFor="delete-workspace-confirm" className="font-medium">
            {t('delete.typeBefore')} <b>{workspace.workspace_name}</b> {t('delete.typeAfter')}
          </label>
          <Input
            id="delete-workspace-confirm"
            autoComplete="off"
            value={typed}
            onChange={(event) => setTyped(event.target.value)}
          />
        </div>
        <FormError>{remove.isError ? errorMessage(remove.error) : null}</FormError>
        <AlertDialogFooter>
          <AlertDialogCancel>{tc('actions.cancel')}</AlertDialogCancel>
          <Button variant="danger" disabled={!matches || remove.isPending} onClick={onDelete}>
            <Trash2 aria-hidden />
            {t('delete.submit')}
          </Button>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}
