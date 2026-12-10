import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { ErrorCode } from '@/api/types/common';
import { AuthLayout } from '@/app/layouts/AuthLayout';
import { FormError } from '@/components/patterns/FormError';
import { FormField } from '@/components/patterns/FormField';
import { Input } from '@/components/ui/input';
import { hasErrorCode } from '@/lib/apiError';
import { useErrorMessage } from '@/lib/useErrorMessage';
import { AuthFooter } from '../components/AuthFooter';
import { AuthHeading } from '../components/AuthHeading';
import { AuthSubmit } from '../components/AuthSubmit';
import { loginSchema, type LoginValues } from '../schemas';
import { useLoginMutation } from '../useAuth';

interface LoginLocationState {
  from?: { pathname?: string; search?: string; hash?: string };
}

/** `/login` (canvas: Login). Returns to the page the user came from. */
export function LoginPage() {
  const { t } = useTranslation('auth');
  const errorMessage = useErrorMessage();
  const navigate = useNavigate();
  const from = (useLocation().state as LoginLocationState | null)?.from;
  const redirectTo = from?.pathname
    ? `${from.pathname}${from.search ?? ''}${from.hash ?? ''}`
    : '/workspaces';

  const login = useLoginMutation();
  const form = useForm<LoginValues>({
    resolver: zodResolver(loginSchema),
    defaultValues: { username_or_email: '', password: '' },
  });
  const { errors } = form.formState;

  const credentialsRejected = hasErrorCode(
    login.error,
    ErrorCode.INVALID_CREDENTIALS,
    ErrorCode.LOGIN_FAILED,
    ErrorCode.USER_NOT_ACTIVE
  );

  const onSubmit = form.handleSubmit((values) =>
    login.mutate(values, {
      onSuccess: () => void navigate(redirectTo, { replace: true }),
    })
  );

  return (
    <AuthLayout>
      <AuthHeading title={t('login.title')} subtitle={t('login.subtitle')} />
      <form noValidate onSubmit={onSubmit} className="flex flex-col gap-4">
        <FormField label={t('login.identifier')} error={errors.username_or_email?.message}>
          {(control) => (
            <Input
              {...control}
              autoComplete="username"
              autoFocus
              {...form.register('username_or_email')}
            />
          )}
        </FormField>
        <FormField
          label={t('login.password')}
          labelAside={
            <Link to="/forgot-password" className="text-small text-muted hover:text-fg">
              {t('login.forgot')}
            </Link>
          }
          error={
            errors.password?.message ??
            (credentialsRejected ? errorMessage(login.error) : undefined)
          }
        >
          {(control) => (
            <Input
              {...control}
              type="password"
              autoComplete="current-password"
              {...form.register('password')}
            />
          )}
        </FormField>
        <FormError>
          {login.isError && !credentialsRejected ? errorMessage(login.error) : null}
        </FormError>
        <AuthSubmit pending={login.isPending}>{t('login.submit')}</AuthSubmit>
      </form>
      <AuthFooter>
        {t('login.noAccount')} <Link to="/register">{t('login.register')}</Link>
      </AuthFooter>
    </AuthLayout>
  );
}
