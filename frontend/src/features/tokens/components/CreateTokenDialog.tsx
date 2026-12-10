import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { useTranslation } from 'react-i18next';
import type { PATCreateResponse } from '@/api/types/tokens';
import { FormError } from '@/components/patterns/FormError';
import { FormField } from '@/components/patterns/FormField';
import { InputWithUnit } from '@/components/patterns/InputWithUnit';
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
import { useErrorMessage } from '@/lib/useErrorMessage';
import { createTokenSchema, type CreateTokenValues } from '../schemas';
import { useCreatePatMutation } from '../useTokens';

/** Create token (canvas: Dialogs · Create token). The raw token is shown on the page afterwards. */
export function CreateTokenDialog({
  open,
  onOpenChange,
  onCreated,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onCreated: (token: PATCreateResponse) => void;
}) {
  const { t } = useTranslation('settings');
  const { t: tc } = useTranslation();
  const errorMessage = useErrorMessage();
  const create = useCreatePatMutation();
  const form = useForm<CreateTokenValues>({
    resolver: zodResolver(createTokenSchema),
    defaultValues: { name: '', expires_in_days: '90' },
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
      {
        name: values.name,
        expires_in_days: values.expires_in_days === '' ? null : Number(values.expires_in_days),
      },
      {
        onSuccess: (token) => {
          onCreated(token);
          changeOpen(false);
        },
      }
    )
  );

  return (
    <Dialog open={open} onOpenChange={changeOpen}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t('tokens.dialog.title')}</DialogTitle>
          <DialogDescription>{t('tokens.dialog.description')}</DialogDescription>
        </DialogHeader>
        <form noValidate onSubmit={onSubmit} className="flex flex-col gap-4">
          <FormField
            label={t('tokens.dialog.name')}
            hint={t('tokens.dialog.nameHint')}
            error={errors.name?.message}
          >
            {(control) => (
              <Input
                {...control}
                autoComplete="off"
                placeholder="work-laptop"
                {...form.register('name')}
              />
            )}
          </FormField>
          <FormField
            label={t('tokens.dialog.expires')}
            hint={t('tokens.dialog.expiresHint')}
            error={errors.expires_in_days?.message}
          >
            {(control) => (
              <InputWithUnit
                {...control}
                unit={t('tokens.dialog.days')}
                inputMode="numeric"
                {...form.register('expires_in_days')}
              />
            )}
          </FormField>
          <FormError>{create.isError ? errorMessage(create.error) : null}</FormError>
          <DialogFooter>
            <DialogClose asChild>
              <Button>{tc('actions.cancel')}</Button>
            </DialogClose>
            <Button type="submit" variant="primary" disabled={create.isPending}>
              {t('tokens.dialog.submit')}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
