import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { FormError } from '@/components/patterns/FormError';
import { FormField } from '@/components/patterns/FormField';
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
import { Textarea } from '@/components/ui/textarea';
import { notify } from '@/lib/notify';
import { useErrorMessage } from '@/lib/useErrorMessage';
import { createWorkspaceSchema, type CreateWorkspaceValues } from '../schemas';
import { useCreateWorkspaceMutation } from '../useWorkspaces';

/** New workspace (canvas: Dialogs · New workspace). Opens the workspace once created. */
export function CreateWorkspaceDialog({
  open,
  onOpenChange,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const { t } = useTranslation('workspace');
  const { t: tc } = useTranslation();
  const errorMessage = useErrorMessage();
  const navigate = useNavigate();
  const create = useCreateWorkspaceMutation();
  const form = useForm<CreateWorkspaceValues>({
    resolver: zodResolver(createWorkspaceSchema),
    defaultValues: { workspace_name: '', description: '' },
  });
  const { errors } = form.formState;

  const changeOpen = (next: boolean) => {
    if (!next) {
      form.reset();
      create.reset();
    }
    onOpenChange(next);
  };

  const onSubmit = form.handleSubmit((values) =>
    create.mutate(
      { workspace_name: values.workspace_name, description: values.description || null },
      {
        onSuccess: (workspace) => {
          notify.success(t('create.created'), workspace.workspace_name);
          changeOpen(false);
          void navigate(`/workspaces/${workspace.id}`);
        },
      }
    )
  );

  return (
    <Dialog open={open} onOpenChange={changeOpen}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t('create.title')}</DialogTitle>
          <DialogDescription>{t('create.description')}</DialogDescription>
        </DialogHeader>
        <form noValidate onSubmit={onSubmit} className="flex flex-col gap-4">
          <FormField label={t('create.name')} error={errors.workspace_name?.message}>
            {(control) => <Input {...control} {...form.register('workspace_name')} />}
          </FormField>
          <FormField
            label={
              <>
                {t('create.descriptionLabel')}{' '}
                <span className="font-normal text-muted">{t('create.optional')}</span>
              </>
            }
            error={errors.description?.message}
          >
            {(control) => (
              <Textarea
                {...control}
                rows={2}
                placeholder={t('create.descriptionPlaceholder')}
                {...form.register('description')}
              />
            )}
          </FormField>
          <FormError>{create.isError ? errorMessage(create.error) : null}</FormError>
          <DialogFooter>
            <DialogClose asChild>
              <Button>{tc('actions.cancel')}</Button>
            </DialogClose>
            <Button type="submit" variant="primary" disabled={create.isPending}>
              {t('create.submit')}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
