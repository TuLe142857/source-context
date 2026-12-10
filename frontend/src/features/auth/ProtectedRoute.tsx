import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { ApiError } from '@/api/types/common';
import { Delayed } from '@/components/patterns/Delayed';
import { LoadError } from '@/components/patterns/LoadError';
import { PageContainer } from '@/components/patterns/PageContainer';
import { PageSkeleton } from '@/components/patterns/PageSkeleton';
import { useCurrentUserQuery } from '@/features/auth/useAuth';
import { CurrentUserContext } from './CurrentUserContext';

/**
 * Gates the signed-in routes by asking /auth/me (the session lives in HttpOnly cookies, so the
 * client cannot check it locally). 401/403 → /login, remembering the page to come back to.
 * Children render only once the user is known and read it with useCurrentUser().
 */
export function ProtectedRoute() {
  const { t } = useTranslation();
  const location = useLocation();
  const { data: user, isPending, isError, error, refetch, isFetching } = useCurrentUserQuery();

  if (isPending) {
    return (
      <PageContainer>
        <Delayed>
          <PageSkeleton />
        </Delayed>
      </PageContainer>
    );
  }

  if (isError) {
    const status = error instanceof ApiError ? error.status : null;
    if (status === 401 || status === 403) {
      return <Navigate to="/login" replace state={{ from: location }} />;
    }
    return (
      <PageContainer>
        <LoadError
          title={t('loadError.title')}
          error={error}
          onRetry={() => void refetch()}
          retrying={isFetching}
        />
      </PageContainer>
    );
  }

  if (!user) {
    return <Navigate to="/login" replace state={{ from: location }} />;
  }

  return (
    <CurrentUserContext value={user}>
      <Outlet />
    </CurrentUserContext>
  );
}
