import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http as mswHttp, HttpResponse } from 'msw';
import { beforeEach, describe, expect, it } from 'vitest';
import i18n from '@/i18n';
import { installMatchMedia } from '@/test/matchMedia';
import { mockSignedInBackend, renderApp, testUser, testWorkspace } from '@/test/renderApp';
import { API_URL, server } from '@/test/server';

function breadcrumb() {
  return within(screen.getByRole('navigation', { name: 'Breadcrumb' }));
}

describe('app shell', () => {
  beforeEach(async () => {
    installMatchMedia(false, 1280);
    await i18n.changeLanguage('en');
  });

  describe('routes', () => {
    beforeEach(() => {
      mockSignedInBackend();
    });

    it('sends / to the workspace list, with the header and breadcrumb', async () => {
      const { router } = renderApp('/');

      await waitFor(() => expect(router.state.location.pathname).toBe('/workspaces'));
      expect(await breadcrumb().findByText('Workspaces')).toHaveAttribute('aria-current', 'page');
      expect(screen.getByRole('button', { name: 'Account' })).toHaveTextContent('AN');
    });

    it('opens a workspace on its Repositories tab', async () => {
      const { router } = renderApp(`/workspaces/${testWorkspace.id}`);

      expect(
        await screen.findByRole('heading', { level: 1, name: testWorkspace.workspace_name })
      ).toBeInTheDocument();
      await waitFor(() =>
        expect(router.state.location.pathname).toBe('/workspaces/7/repositories')
      );

      const tabs = () => within(screen.getByRole('navigation', { name: 'Workspace sections' }));
      await waitFor(() =>
        expect(tabs().getByRole('link', { name: /Repositories/ })).toHaveAttribute(
          'aria-current',
          'page'
        )
      );
      expect(await tabs().findByRole('link', { name: /Members\s*1/ })).toBeInTheDocument();
      // An empty workspace has nothing to index.
      expect(await tabs().findByRole('link', { name: /Repositories\s*0/ })).toBeInTheDocument();
      expect(screen.queryByRole('button', { name: 'Index outdated' })).not.toBeInTheDocument();
      expect(breadcrumb().getByRole('link', { name: 'Workspaces' })).toHaveAttribute(
        'href',
        '/workspaces'
      );
      expect(breadcrumb().getByText(testWorkspace.workspace_name)).toHaveAttribute(
        'aria-current',
        'page'
      );
    });

    it('switches tabs by route', async () => {
      const { router } = renderApp('/workspaces/7/repositories');

      await userEvent.click(await screen.findByRole('link', { name: /Members/ }));

      expect(router.state.location.pathname).toBe('/workspaces/7/members');
    });

    it('shows "workspace not found" for a missing workspace', async () => {
      renderApp('/workspaces/999');

      expect(
        await screen.findByRole('heading', { name: 'Workspace not found' })
      ).toBeInTheDocument();
      expect(screen.getByRole('link', { name: 'Back to workspaces' })).toHaveAttribute(
        'href',
        '/workspaces'
      );
    });

    it('shows a load error with Retry when the workspace cannot load', async () => {
      server.use(mswHttp.get(`${API_URL}/workspaces/:id`, () => HttpResponse.error()));
      renderApp('/workspaces/7');

      const alert = await screen.findByRole('alert');
      expect(alert).toHaveTextContent('Could not load the workspace');
      expect(alert).toHaveTextContent("Can't reach the server");
      expect(within(alert).getByRole('button', { name: 'Retry' })).toBeEnabled();
    });

    it('shows 404 for an unknown page', async () => {
      renderApp('/nowhere');

      expect(await screen.findByRole('heading', { name: 'Page not found' })).toBeInTheDocument();
    });

    it('sends /settings to the account page, and the old password route too', async () => {
      const first = renderApp('/settings');
      await waitFor(() => expect(first.router.state.location.pathname).toBe('/settings/account'));
      expect(
        await within(await screen.findByRole('navigation', { name: 'Breadcrumb' })).findByRole(
          'link',
          { name: 'Settings' }
        )
      ).toBeInTheDocument();
      expect(breadcrumb().getByText('Account')).toHaveAttribute('aria-current', 'page');
      first.unmount();

      const second = renderApp('/settings/password');
      await waitFor(() => expect(second.router.state.location.pathname).toBe('/settings/account'));
    });

    it('translates the shell when the language changes', async () => {
      renderApp('/workspaces/7/members');
      await screen.findByRole('navigation', { name: 'Workspace sections' });

      await i18n.changeLanguage('vi');

      expect(
        await screen.findByRole('navigation', { name: 'Các mục của workspace' })
      ).toBeInTheDocument();
      expect(screen.getByRole('link', { name: /Thành viên/ })).toBeInTheDocument();
      const crumbs = within(screen.getByRole('navigation', { name: 'Đường dẫn' }));
      expect(crumbs.getByRole('link', { name: 'Workspace' })).toBeInTheDocument();
    });
  });

  describe('session', () => {
    it('sends a signed-out visitor to sign in', async () => {
      server.use(
        mswHttp.get(`${API_URL}/auth/me`, () =>
          HttpResponse.json(
            { success: false, error_code: 'UNAUTHORIZED_ERROR', message: 'no session' },
            { status: 401 }
          )
        ),
        mswHttp.post(`${API_URL}/auth/refresh`, () =>
          HttpResponse.json(
            { success: false, error_code: 'INVALID_REFRESH_TOKEN', message: 'no token' },
            { status: 401 }
          )
        ),
        mswHttp.post(`${API_URL}/auth/logout`, () => HttpResponse.json({ success: true }))
      );
      const { router } = renderApp('/workspaces/7');

      await waitFor(() => expect(router.state.location.pathname).toBe('/login'));
      expect(router.state.location.state).toMatchObject({
        from: { pathname: '/workspaces/7' },
      });
    });

    it('shows the session-expired notice on the sign-in page', async () => {
      const { router } = renderApp('/login');
      await router.navigate('/login', { state: { sessionExpired: true } });

      expect(await screen.findByRole('status')).toHaveTextContent('Your session has expired');
    });
  });

  describe('avatar menu', () => {
    it('shows the user, the GitHub status, and changes theme and language in place', async () => {
      mockSignedInBackend();
      renderApp('/workspaces');

      await userEvent.click(await screen.findByRole('button', { name: 'Account' }));
      const menu = await screen.findByRole('menu');
      expect(menu).toHaveTextContent(testUser.full_name ?? '');
      expect(menu).toHaveTextContent(testUser.email);
      expect(within(menu).getByRole('menuitem', { name: /GitHub App/ })).toHaveTextContent(
        'Not connected'
      );

      await userEvent.click(within(menu).getByRole('menuitemradio', { name: 'Dark' }));
      expect(document.documentElement).toHaveClass('dark');

      await userEvent.click(within(menu).getByRole('menuitemradio', { name: 'Tiếng Việt' }));
      expect(await within(menu).findByRole('menuitem', { name: /Đăng xuất/ })).toBeInTheDocument();
      expect(screen.getByRole('menu')).toBeInTheDocument();
    });

    it('signs out: calls the API, goes to /login and drops the cache', async () => {
      const backend = mockSignedInBackend();
      const { router, queryClient } = renderApp('/workspaces');

      await userEvent.click(await screen.findByRole('button', { name: 'Account' }));
      await userEvent.click(await screen.findByRole('menuitem', { name: 'Sign out' }));

      await waitFor(() => expect(router.state.location.pathname).toBe('/login'));
      expect(backend.logoutCalls()).toBe(1);
      expect(queryClient.getQueryCache().getAll()).toHaveLength(0);
    });
  });
});
