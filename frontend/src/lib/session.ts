import { setSessionExpiredHandler } from '@/api/http';
import { queryClient } from '@/lib/queryClient';
import { router } from '@/routes/router';
import { store } from '@/store';
import { logout } from '@/store/authSlice';

/** Pages reachable without a session: no redirect to /login from these. */
const PUBLIC_PATHS = ['/login', '/register', '/forgot-password'];

/**
 * Called by the http client when the access token was rejected and the
 * refresh token is missing, invalid or expired: drop the user and go to the
 * login page, remembering where they were.
 */
export function setupSessionHandling(): void {
  setSessionExpiredHandler(() => {
    store.dispatch(logout());

    const { pathname, search, hash } = window.location;
    if (PUBLIC_PATHS.includes(pathname)) {
      queryClient.clear();
      return;
    }
    // Navigate first so protected pages unmount before their queries are cleared
    // (otherwise they would refetch and fail again).
    void router
      .navigate('/login', { replace: true, state: { from: { pathname, search, hash } } })
      .then(() => queryClient.clear());
  });
}
