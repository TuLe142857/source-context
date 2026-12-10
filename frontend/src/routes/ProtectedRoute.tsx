import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { Loader2 } from 'lucide-react';
import { useCurrentUserQuery } from '@/hooks/useAuth';
import { Button } from '@/components/ui/button';
import { getErrorMessage } from '@/lib/errors';
import { ApiError } from '@/api/types/common';
import { CurrentUserContext } from '@/features/auth/CurrentUserContext';

/**
 * Gates authenticated routes by asking /auth/me (the session is in HttpOnly
 * cookies, so the client cannot check it locally). 401 -> /login, keeping the
 * page to come back to after logging in.
 */
export function ProtectedRoute() {
  const location = useLocation();
  const { data: user, isPending, isError, error, refetch, isFetching } = useCurrentUserQuery();

  if (isPending) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <Loader2 className="w-8 h-8 text-primary animate-spin" />
      </div>
    );
  }

  if (isError) {
    const status = error instanceof ApiError ? error.status : null;
    if (status === 401 || status === 403) {
      return <Navigate to="/login" replace state={{ from: location }} />;
    }
    return (
      <div className="min-h-screen flex flex-col items-center justify-center gap-4 p-4 text-center">
        <p className="text-sm text-muted-foreground">{getErrorMessage(error)}</p>
        <Button variant="secondary" onClick={() => void refetch()} disabled={isFetching}>
          {isFetching ? <Loader2 className="w-4 h-4 animate-spin" /> : 'Thử lại'}
        </Button>
      </div>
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
