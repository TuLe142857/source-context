import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { Link, useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { ErrorCode } from '@/api/types/common';
import { AuthLayout } from '@/app/layouts/AuthLayout';
import { FormError } from '@/components/patterns/FormError';
import { FormField } from '@/components/patterns/FormField';
import { Input } from '@/components/ui/input';
import { hasErrorCode, isClientError } from '@/lib/apiError';
import { notify } from '@/lib/notify';
import { formatSeconds, useCountdown } from '@/lib/useCountdown';
import { useErrorMessage } from '@/lib/useErrorMessage';
import { AuthFooter } from '../components/AuthFooter';
import { AuthHeading } from '../components/AuthHeading';
import { AuthSubmit } from '../components/AuthSubmit';
import { StepIndicator } from '../components/StepIndicator';
import { TextButton } from '../components/TextButton';
import {
  registerEmailSchema,
  registerVerifySchema,
  type RegisterEmailValues,
  type RegisterVerifyValues,
} from '../schemas';
import {
  useRegisterRequestOtpMutation,
  useRegisterVerifyOtpMutation,
  useResendRegisterOtpMutation,
} from '../useAuth';

/** Seconds before another code can be requested (canvas: "Resend in 0:42"). */
const RESEND_COOLDOWN = 60;

function EmailStep({
  initialEmail,
  onSent,
}: {
  initialEmail: string;
  onSent: (email: string) => void;
}) {
  const { t } = useTranslation('auth');
  const errorMessage = useErrorMessage();
  const requestOtp = useRegisterRequestOtpMutation();
  const form = useForm<RegisterEmailValues>({
    resolver: zodResolver(registerEmailSchema),
    defaultValues: { email: initialEmail },
  });

  const onSubmit = form.handleSubmit(({ email }) =>
    requestOtp.mutate({ email }, { onSuccess: () => onSent(email) })
  );
  const fieldError = isClientError(requestOtp.error) ? errorMessage(requestOtp.error) : undefined;

  return (
    <>
      <AuthHeading title={t('register.emailTitle')} subtitle={t('register.emailSubtitle')} />
      <form noValidate onSubmit={onSubmit} className="flex flex-col gap-4">
        <FormField
          label={t('register.email')}
          error={form.formState.errors.email?.message ?? fieldError}
        >
          {(control) => (
            <Input
              {...control}
              type="email"
              autoComplete="email"
              autoFocus
              {...form.register('email')}
            />
          )}
        </FormField>
        <FormError>
          {requestOtp.isError && !fieldError ? errorMessage(requestOtp.error) : null}
        </FormError>
        <AuthSubmit pending={requestOtp.isPending}>{t('register.send')}</AuthSubmit>
      </form>
    </>
  );
}

function VerifyStep({ email, onChangeEmail }: { email: string; onChangeEmail: () => void }) {
  const { t } = useTranslation('auth');
  const errorMessage = useErrorMessage();
  const navigate = useNavigate();
  const verify = useRegisterVerifyOtpMutation();
  const resend = useResendRegisterOtpMutation();
  // The previous step just sent a code: wait before offering another one.
  const countdown = useCountdown(RESEND_COOLDOWN);

  const form = useForm<RegisterVerifyValues>({
    resolver: zodResolver(registerVerifySchema),
    defaultValues: { otp: '', full_name: '', username: '', password: '' },
  });
  const { errors } = form.formState;

  const onSubmit = form.handleSubmit((values) =>
    verify.mutate(
      {
        email,
        otp: values.otp,
        username: values.username,
        password: values.password,
        full_name: values.full_name || null,
      },
      { onSuccess: () => void navigate('/workspaces', { replace: true }) }
    )
  );

  const onResend = () =>
    resend.mutate(
      { email },
      {
        onSuccess: () => {
          countdown.start(RESEND_COOLDOWN);
          notify.success(t('register.resent'));
        },
        onError: (error) => notify.error(error),
      }
    );

  const otpError = hasErrorCode(verify.error, ErrorCode.INVALID_CODE, ErrorCode.CODE_EXPIRED)
    ? errorMessage(verify.error)
    : undefined;
  const usernameError = hasErrorCode(verify.error, ErrorCode.RESOURCE_ALREADY_EXISTS)
    ? errorMessage(verify.error)
    : undefined;
  const formError =
    verify.isError && !otpError && !usernameError ? errorMessage(verify.error) : null;

  return (
    <>
      <AuthHeading
        title={t('register.verifyTitle')}
        subtitle={
          <>
            {t('register.sentTo')} <span className="font-semibold text-fg">{email}</span> ·{' '}
            <TextButton onClick={onChangeEmail}>{t('register.changeEmail')}</TextButton>
          </>
        }
      />
      <form noValidate onSubmit={onSubmit} className="flex flex-col gap-4">
        <FormField label={t('register.otp')} error={errors.otp?.message ?? otpError}>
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
                <span>{t('register.expires')}</span>
                <span>
                  {t('register.noCode')}{' '}
                  <TextButton
                    onClick={onResend}
                    disabled={countdown.secondsLeft > 0 || resend.isPending}
                  >
                    {countdown.secondsLeft > 0
                      ? t('register.resendIn', { time: formatSeconds(countdown.secondsLeft) })
                      : t('register.resend')}
                  </TextButton>
                </span>
              </div>
            </>
          )}
        </FormField>
        <div aria-hidden className="my-1 h-px bg-border" />
        <FormField
          label={
            <>
              {t('register.fullName')}{' '}
              <span className="font-normal text-muted">{t('register.optional')}</span>
            </>
          }
          error={errors.full_name?.message}
        >
          {(control) => <Input {...control} autoComplete="name" {...form.register('full_name')} />}
        </FormField>
        <FormField label={t('register.username')} error={errors.username?.message ?? usernameError}>
          {(control) => (
            <Input {...control} autoComplete="username" {...form.register('username')} />
          )}
        </FormField>
        <FormField
          label={t('register.password')}
          hint={t('register.passwordHint')}
          error={errors.password?.message}
        >
          {(control) => (
            <Input
              {...control}
              type="password"
              autoComplete="new-password"
              {...form.register('password')}
            />
          )}
        </FormField>
        <FormError>{formError}</FormError>
        <AuthSubmit pending={verify.isPending}>{t('register.submit')}</AuthSubmit>
      </form>
    </>
  );
}

/** `/register` (canvas: Register): email → code + account details. */
export function RegisterPage() {
  const { t } = useTranslation('auth');
  const [email, setEmail] = useState('');
  const [step, setStep] = useState<'email' | 'verify'>('email');

  return (
    <AuthLayout width="md">
      <StepIndicator current={step === 'email' ? 1 : 2} total={2} />
      {step === 'email' ? (
        <EmailStep
          initialEmail={email}
          onSent={(sentTo) => {
            setEmail(sentTo);
            setStep('verify');
          }}
        />
      ) : (
        <VerifyStep email={email} onChangeEmail={() => setStep('email')} />
      )}
      <AuthFooter>
        {t('register.haveAccount')} <Link to="/login">{t('register.signIn')}</Link>
      </AuthFooter>
    </AuthLayout>
  );
}
