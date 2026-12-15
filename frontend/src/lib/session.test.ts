import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { setSessionExpiredHandler } from '@/api/http';
import { router } from '@/app/router';
import { ME_QUERY_KEY } from '@/features/auth/useAuth';
import { queryClient } from '@/lib/queryClient';
import { setupSessionHandling } from '@/lib/session';
import { testUser } from '@/test/renderApp';

vi.mock('@/api/http', () => ({ setSessionExpiredHandler: vi.fn() }));
vi.mock('@/app/router', () => ({ router: { navigate: vi.fn(() => Promise.resolve()) } }));

/** The handler setupSessionHandling() registers with the http client. */
function expireSession(): void {
  setupSessionHandling();
  const handler = vi.mocked(setSessionExpiredHandler).mock.calls.at(-1)?.[0];
  handler?.();
}

describe('session expiry', () => {
  beforeEach(() => {
    window.history.pushState({}, '', '/workspaces/7');
  });

  afterEach(() => {
    queryClient.clear();
    vi.clearAllMocks();
  });

  it('shows the session-expired notice when a user was signed in', () => {
    queryClient.setQueryData(ME_QUERY_KEY, testUser);

    expireSession();

    expect(router.navigate).toHaveBeenCalledWith('/login', {
      replace: true,
      state: { from: { pathname: '/workspaces/7', search: '', hash: '' }, sessionExpired: true },
    });
  });

  it('does not show it on a first visit without a session', () => {
    expireSession();

    expect(router.navigate).toHaveBeenCalledWith('/login', {
      replace: true,
      state: { from: { pathname: '/workspaces/7', search: '', hash: '' }, sessionExpired: false },
    });
  });
});
