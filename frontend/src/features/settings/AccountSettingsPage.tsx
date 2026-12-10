import { useState, type ReactNode } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { CircleCheck } from 'lucide-react';
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { ErrorCode } from '@/api/types/common';
import { FormError } from '@/components/patterns/FormError';
import { FormField } from '@/components/patterns/FormField';
import { PageHeader } from '@/components/patterns/PageHeader';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { changePasswordSchema, type ChangePasswordValues } from '@/features/auth/schemas';
import { useChangePasswordMutation } from '@/features/auth/useAuth';
import { useCurrentUser } from '@/features/auth/useCurrentUser';
import { hasErrorCode } from '@/lib/apiError';
import { useErrorMessage } from '@/lib/useErrorMessage';

function Detail({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="min-w-0">
      <dt className="text-small text-muted">{label}</dt>
      <dd className="font-medium [overflow-wrap:anywhere]">{children}</dd>
    </div>
  );
}

/** `/settings/account` (canvas: ChangePassword): read-only details and change password. */
export function AccountSettingsPage() {
  const { t } = useTranslation('settings');
  const user = useCurrentUser();
  const errorMessage = useErrorMessage();
  const change = useChangePasswordMutation();
  const [saved, setSaved] = useState(false);
  const form = useForm<ChangePasswordValues>({
    resolver: zodResolver(
      changePasswordSchema.refine((v) => v.new_password !== v.current_password, {
        message: 'samePassword',
        path: ['new_password'],
      })
    ),
    defaultValues: { current_password: '', new_password: '', confirm: '' },
  });
  const { errors } = form.formState;

  const onSubmit = form.handleSubmit((values) =>
    change.mutate(
      { current_password: values.current_password, new_password: values.new_password },
      {
        onSuccess: () => {
          setSaved(true);
          form.reset();
        },
      }
    )
  );
  const currentError = hasErrorCode(
    change.error,
    ErrorCode.INVALID_CREDENTIALS,
    ErrorCode.LOGIN_FAILED,
    ErrorCode.BAD_REQUEST
  )
    ? errorMessage(change.error)
    : undefined;
  const newPasswordError =
    errors.new_password?.message === 'samePassword'
      ? t('account.samePassword')
      : errors.new_password?.message;

  return (
    <>
      <PageHeader title={t('account.title')} />
      <section aria-labelledby="acc-info" className="flex flex-col gap-3">
        <h2 id="acc-info" className="text-h2">
          {t('account.details')}
        </h2>
        <dl className="grid grid-cols-2 gap-x-6 gap-y-4 rounded-table border bg-surface px-6 py-5 max-md:grid-cols-1">
          <Detail label={t('account.username')}>{user.username}</Detail>
          <Detail label={t('account.email')}>{user.email}</Detail>
          <Detail label={t('account.fullName')}>{user.full_name || '—'}</Detail>
          <Detail label={t('account.github')}>
            <span className="inline-flex flex-wrap items-center gap-2">
              {user.github_username ? `@${user.github_username}` : t('account.githubNone')}
              <Link
                to="/settings/github"
                className="text-small font-normal text-muted hover:text-fg"
              >
                {t('account.manage')}
              </Link>
            </span>
          </Detail>
        </dl>
        <p className="text-small text-muted">{t('account.readOnly')}</p>
      </section>

      <section aria-labelledby="acc-pw" className="flex flex-col gap-3 pt-2">
        <div>
          <h2 id="acc-pw" className="text-h2">
            {t('account.password')}
          </h2>
          <p className="mt-1 max-w-140 text-muted">{t('account.passwordSubtitle')}</p>
        </div>
        {saved && (
          <p role="status" className="flex items-center gap-2 text-ok">
            <CircleCheck aria-hidden className="size-4" />
            {t('account.done')}
          </p>
        )}
        <form
          noValidate
          onSubmit={onSubmit}
          onChange={() => saved && setSaved(false)}
          className="flex max-w-120 flex-col gap-5 rounded-table border bg-surface p-6"
        >
          <FormField
            label={t('account.current')}
            labelAside={
              <Link to="/forgot-password" className="text-small text-muted hover:text-fg">
                {t('account.forgot')}
              </Link>
            }
            error={errors.current_password?.message ?? currentError}
          >
            {(control) => (
              <Input
                {...control}
                type="password"
                autoComplete="current-password"
                {...form.register('current_password')}
              />
            )}
          </FormField>
          <div aria-hidden className="h-px bg-border" />
          <FormField
            label={t('account.newPassword')}
            hint={t('account.passwordHint')}
            error={newPasswordError}
          >
            {(control) => (
              <Input
                {...control}
                type="password"
                autoComplete="new-password"
                {...form.register('new_password')}
              />
            )}
          </FormField>
          <FormField label={t('account.confirm')} error={errors.confirm?.message}>
            {(control) => (
              <Input
                {...control}
                type="password"
                autoComplete="new-password"
                {...form.register('confirm')}
              />
            )}
          </FormField>
          <FormError>
            {change.isError && !currentError ? errorMessage(change.error) : null}
          </FormError>
          <div className="flex flex-wrap gap-2">
            <Button type="submit" variant="primary" disabled={change.isPending}>
              {t('account.submit')}
            </Button>
            <Button onClick={() => form.reset()}>{t('account.cancel')}</Button>
          </div>
        </form>
      </section>
    </>
  );
}
