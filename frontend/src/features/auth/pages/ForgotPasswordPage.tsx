import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { ArrowLeft, Check } from 'lucide-react';
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { ErrorCode } from '@/api/types/common';
import { AuthLayout } from '@/app/layouts/AuthLayout';
import { FormError } from '@/components/patterns/FormError';
import { FormField } from '@/components/patterns/FormField';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { hasErrorCode, isClientError } from '@/lib/apiError';
import { notify } from '@/lib/notify';
import { useErrorMessage } from '@/lib/useErrorMessage';
import { AuthHeading } from '../components/AuthHeading';
import { AuthSubmit } from '../components/AuthSubmit';
import { StepIndicator } from '../components/StepIndicator';
import { TextButton } from '../components/TextButton';
import { forgotSchema, resetSchema, type ForgotValues, type ResetValues } from '../schemas';
import { useForgotPasswordMutation, useResetPasswordMutation } from '../useAuth';

interface Account {
  identifier: string;
  maskedEmail: string;
}

function RequestStep({ initial, onSent }: { initial: string; onSent: (account: Account) => void }) {
  const { t } = useTranslation('auth');
  const errorMessage = useErrorMessage();
  const forgot = useForgotPasswordMutation();
  const form = useForm<ForgotValues>({
    resolver: zodResolver(forgotSchema),
    defaultValues: { username_or_email: initial },
  });
  const onSubmit = form.handleSubmit(({ username_or_email }) =>
    forgot.mutate(
      { username_or_email },
      {
        onSuccess: (res) =>
          onSent({ identifier: username_or_email, maskedEmail: res.masked_email }),
      }
    )
  );
  const fieldError = isClientError(forgot.error) ? errorMessage(forgot.error) : undefined;

  return (
    <>
      <AuthHeading title={t('forgot.title')} subtitle={t('forgot.subtitle')} />
      <form noValidate onSubmit={onSubmit} className="flex flex-col gap-4">
        <FormField
          label={t('forgot.identifier')}
          error={form.formState.errors.username_or_email?.message ?? fieldError}
        >
          {(control) => (
            <Input
              {...control}
              autoComplete="username"
              autoFocus
              {...form.register('username_or_email')}
            />
          )}
        </FormField>
        <FormError>{forgot.isError && !fieldError ? errorMessage(forgot.error) : null}</FormError>
        <AuthSubmit pending={forgot.isPending}>{t('forgot.send')}</AuthSubmit>
      </form>
    </>
  );
}

function ResetStep({
  account,
  onChangeAccount,
  onDone,
}: {
  account: Account;
  onChangeAccount: () => void;
  onDone: () => void;
}) {
  const { t } = useTranslation('auth');
  const errorMessage = useErrorMessage();
  const reset = useResetPasswordMutation();
  const resend = useForgotPasswordMutation();
  const form = useForm<ResetValues>({
    resolver: zodResolver(resetSchema),
    defaultValues: { otp: '', new_password: '', confirm: '' },
  });
  const { errors } = form.formState;

  const onSubmit = form.handleSubmit((values) =>
    reset.mutate(
      {
        username_or_email: account.identifier,
        otp: values.otp,
        new_password: values.new_password,
      },
      { onSuccess: onDone }
    )
  );
  const onResend = () =>
    resend.mutate(
      { username_or_email: account.identifier },
      {
        onSuccess: () => notify.success(t('forgot.resent')),
        onError: (error) => notify.error(error),
      }
    );

  const otpError = hasErrorCode(reset.error, ErrorCode.INVALID_CODE, ErrorCode.CODE_EXPIRED)
    ? errorMessage(reset.error)
    : undefined;

  return (
    <>
      <AuthHeading
        title={t('forgot.resetTitle')}
        subtitle={
          <>
            {t('forgot.sentTo')}{' '}
            <span className="font-semibold text-fg">{account.maskedEmail}</span> ·{' '}
            <TextButton onClick={onChangeAccount}>{t('forgot.changeAccount')}</TextButton>
          </>
        }
      />
      <form noValidate onSubmit={onSubmit} className="flex flex-col gap-4">
        <FormField label={t('forgot.otp')} error={errors.otp?.message ?? otpError}>
          {(control) => (
            <>
              <Input
                {...control}
                inputMode="numeric"
                autoComplete="one-time-code"
                maxLength={6}
                autoFocus
                className="text-h2 font-semibold tracking-[0.6em]"
                {...form.register('otp')}
              />
              <div className="flex flex-wrap justify-between gap-2 text-small text-muted">
                <span>{t('forgot.expires')}</span>
                <TextButton onClick={onResend} disabled={resend.isPending}>
                  {t('forgot.resend')}
                </TextButton>
              </div>
            </>
          )}
        </FormField>
        <div aria-hidden className="my-1 h-px bg-border" />
        <FormField
          label={t('forgot.newPassword')}
          hint={t('forgot.passwordHint')}
          error={errors.new_password?.message}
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
        <FormField label={t('forgot.confirm')} error={errors.confirm?.message}>
          {(control) => (
            <Input
              {...control}
              type="password"
              autoComplete="new-password"
              {...form.register('confirm')}
            />
          )}
        </FormField>
        <FormError>{reset.isError && !otpError ? errorMessage(reset.error) : null}</FormError>
        <AuthSubmit pending={reset.isPending}>{t('forgot.submit')}</AuthSubmit>
      </form>
    </>
  );
}

/** `/forgot-password` (canvas: ForgotPassword): account → code + new password → done. */
export function ForgotPasswordPage() {
  const { t } = useTranslation('auth');
  const [account, setAccount] = useState<Account | null>(null);
  const [done, setDone] = useState(false);

  return (
    <AuthLayout width="md">
      {done ? (
        <div className="flex flex-col items-start gap-5">
          <span className="inline-flex size-11 items-center justify-center rounded-full bg-subtle text-ok">
            <Check aria-hidden className="size-5" />
          </span>
          <AuthHeading title={t('forgot.doneTitle')} subtitle={t('forgot.doneSubtitle')} />
          <Button asChild variant="primary" className="h-11 w-full font-semibold">
            <Link to="/login">{t('forgot.signIn')}</Link>
          </Button>
        </div>
      ) : (
        <>
          <StepIndicator current={account ? 2 : 1} total={2} />
          {account ? (
            <ResetStep
              account={account}
              onChangeAccount={() => setAccount(null)}
              onDone={() => setDone(true)}
            />
          ) : (
            <RequestStep initial="" onSent={setAccount} />
          )}
        </>
      )}
      <p>
        <Link to="/login" className="inline-flex items-center gap-1.5 text-muted hover:text-fg">
          <ArrowLeft aria-hidden className="size-3.5" />
          {t('forgot.back')}
        </Link>
      </p>
    </AuthLayout>
  );
}
