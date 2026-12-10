import { useForm, Controller } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { useTranslation } from 'react-i18next';
import { SOURCE_LANGUAGES } from '@/api/types/project';
import type { ProjectResponse } from '@/api/types/project';
import type { RepositoryResponse } from '@/api/types/repository';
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
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import { isClientError } from '@/lib/apiError';
import { notify } from '@/lib/notify';
import { useErrorMessage } from '@/lib/useErrorMessage';
import { projectSchema, type ProjectValues } from '../schemas';
import { useCreateProjectMutation, useUpdateProjectMutation } from '../useProjects';

/**
 * Add or edit a project (canvas: Dialogs · Add project / Edit project): a folder path and a
 * language from a dropdown. Mount it with a `key` so the form starts from the right values.
 */
export function ProjectDialog({
  repository,
  project,
  open,
  onOpenChange,
}: {
  repository: RepositoryResponse;
  /** Edit this project; omit to add one. */
  project?: ProjectResponse;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const { t } = useTranslation('repository');
  const { t: tc } = useTranslation();
  const errorMessage = useErrorMessage();
  const create = useCreateProjectMutation(repository.workspace_id);
  const update = useUpdateProjectMutation(repository.workspace_id);
  const mutation = project ? update : create;
  const form = useForm<ProjectValues>({
    resolver: zodResolver(projectSchema),
    defaultValues: { path: project?.path ?? '', language: project?.language ?? 'python' },
  });

  const onSubmit = form.handleSubmit((values) => {
    const done = (title: string) => () => {
      notify.success(title, `${repository.name} · ${values.path || '/'}`);
      onOpenChange(false);
    };
    if (project) {
      update.mutate(
        { projectId: project.id, data: values },
        { onSuccess: done(t('project.saved')) }
      );
    } else {
      create.mutate(
        { repositoryId: repository.id, data: values },
        { onSuccess: done(t('project.added')) }
      );
    }
  });
  const pathError = isClientError(mutation.error) ? errorMessage(mutation.error) : undefined;

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{project ? t('project.editTitle') : t('project.addTitle')}</DialogTitle>
          <DialogDescription>
            {t('project.addSubtitle', {
              repository: `${repository.name} · ${repository.branch_name}`,
            })}
          </DialogDescription>
        </DialogHeader>
        <form noValidate onSubmit={onSubmit} className="flex flex-col gap-4">
          <FormField
            label={t('project.path')}
            hint={t('project.pathHint')}
            error={form.formState.errors.path?.message ?? pathError}
          >
            {(control) => (
              <Input
                {...control}
                placeholder="backend/"
                autoComplete="off"
                {...form.register('path')}
              />
            )}
          </FormField>
          <FormField label={t('project.language')}>
            {(control) => (
              <Controller
                control={form.control}
                name="language"
                render={({ field }) => (
                  <Select value={field.value} onValueChange={field.onChange}>
                    <SelectTrigger {...control}>
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      {SOURCE_LANGUAGES.map((language) => (
                        <SelectItem key={language} value={language}>
                          {language}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                )}
              />
            )}
          </FormField>
          {project && <p className="text-small text-muted">{t('project.editNote')}</p>}
          <FormError>
            {mutation.isError && !pathError ? errorMessage(mutation.error) : null}
          </FormError>
          <DialogFooter>
            <DialogClose asChild>
              <Button>{tc('actions.cancel')}</Button>
            </DialogClose>
            <Button type="submit" variant="primary" disabled={mutation.isPending}>
              {project ? t('project.save') : t('project.add')}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
