import { setSessionExpiredHandler } from '@/api/http';
import { router } from '@/app/router';
import { ME_QUERY_KEY } from '@/features/auth/useAuth';
import { queryClient } from '@/lib/queryClient';

/** Pages reachable without a session: no redirect to /login from these. */
const PUBLIC_PATHS = ['/login', '/register', '/forgot-password'];

/**
 * Called by the http client when the access token was rejected and the
 * refresh token is missing, invalid or expired: drop the user and go to the
 * login page, remembering where they were. The "session expired" notice shows
 * only if a user was signed in during this visit: a first visit without a
 * session just lands on the login page.
 */
export function setupSessionHandling(): void {
  setSessionExpiredHandler(() => {
    const { pathname, search, hash } = window.location;
    if (PUBLIC_PATHS.includes(pathname)) {
      queryClient.clear();
      return;
    }
    const hadSession = queryClient.getQueryData(ME_QUERY_KEY) !== undefined;
    // Navigate first so protected pages unmount before their queries are cleared
    // (otherwise they would refetch and fail again).
    void router
      .navigate('/login', {
        replace: true,
        state: { from: { pathname, search, hash }, sessionExpired: hadSession },
      })
      .then(() => queryClient.clear());
  });
}
