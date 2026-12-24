import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http as mswHttp, HttpResponse } from 'msw';
import { beforeEach, describe, expect, it } from 'vitest';
import i18n from '@/i18n';
import { installMatchMedia } from '@/test/matchMedia';
import { mockSignedInBackend, renderApp } from '@/test/renderApp';
import { API_URL, server } from '@/test/server';

const ok = (data: unknown) => HttpResponse.json({ success: true, data, message: null });

describe('settings', () => {
  beforeEach(async () => {
    installMatchMedia(false, 1280);
    await i18n.changeLanguage('en');
    mockSignedInBackend();
  });

  describe('account', () => {
    it('validates and changes the password', async () => {
      let body: unknown = null;
      server.use(
        mswHttp.post(`${API_URL}/auth/password/change`, async ({ request }) => {
          body = await request.json();
          return ok(null);
        })
      );
      renderApp('/settings/account');

      await userEvent.type(await screen.findByLabelText('Current password'), 'old-password');
      await userEvent.type(screen.getByLabelText('New password'), 'old-password');
      await userEvent.type(screen.getByLabelText('Confirm new password'), 'other');
      await userEvent.click(screen.getByRole('button', { name: 'Update password' }));
      expect(
        await screen.findByText('The new password must be different from the current one.')
      ).toBeInTheDocument();
      expect(screen.getByText('The passwords do not match.')).toBeInTheDocument();

      await userEvent.clear(screen.getByLabelText('New password'));
      await userEvent.type(screen.getByLabelText('New password'), 'brand-new-password');
      await userEvent.clear(screen.getByLabelText('Confirm new password'));
      await userEvent.type(screen.getByLabelText('Confirm new password'), 'brand-new-password');
      await userEvent.click(screen.getByRole('button', { name: 'Update password' }));

      expect(await screen.findByRole('status')).toHaveTextContent('Password updated.');
      expect(body).toEqual({
        current_password: 'old-password',
        new_password: 'brand-new-password',
      });
    });
  });

  describe('tokens', () => {
    it('creates a token and shows it once', async () => {
      let body: unknown = null;
      server.use(
        mswHttp.get(`${API_URL}/user/tokens`, () => ok([])),
        mswHttp.post(`${API_URL}/user/tokens`, async ({ request }) => {
          body = await request.json();
          return ok({
            id: 5,
            name: 'work-laptop',
            raw_token: 'sc_pat_secret123',
            token_prefix: 'sc_pat_secr',
            expires_at: null,
          });
        })
      );
      renderApp('/settings/tokens');

      expect(await screen.findByText('No tokens yet')).toBeInTheDocument();
      await userEvent.click(screen.getAllByRole('button', { name: 'Create token' })[0]);
      const dialog = await screen.findByRole('dialog');
      await userEvent.type(within(dialog).getByLabelText('Token name'), 'work-laptop');
      const expires = within(dialog).getByLabelText('Expires in');
      await userEvent.clear(expires);
      await userEvent.type(expires, '5000');
      await userEvent.click(within(dialog).getByRole('button', { name: 'Create token' }));
      expect(
        await within(dialog).findByText('Enter a whole number from 1 to 3650.')
      ).toBeInTheDocument();

      await userEvent.clear(expires);
      await userEvent.click(within(dialog).getByRole('button', { name: 'Create token' }));

      expect(await screen.findByText('Token “work-laptop” created')).toBeInTheDocument();
      expect(screen.getByText('sc_pat_secret123')).toBeInTheDocument();
      expect(body).toEqual({ name: 'work-laptop', expires_in_days: null });
    });

    it('revokes an active token and keeps it in the list as revoked', async () => {
      let revoked = false;
      server.use(
        mswHttp.get(`${API_URL}/user/tokens`, () =>
          ok([
            {
              id: 1,
              name: 'ci-evaluation',
              token_prefix: 'sc_pat_a81c',
              created_at: '2026-09-02T10:00:00Z',
              is_revoked: revoked,
              expires_at: null,
              last_used_at: null,
            },
            {
              id: 2,
              name: 'old-desktop',
              token_prefix: 'sc_pat_0d3e',
              created_at: '2019-06-15T10:00:00Z',
              is_revoked: false,
              expires_at: '2020-01-01T00:00:00Z',
            },
            {
              id: 3,
              name: 'macbook-cli',
              token_prefix: 'sc_pat_c27e',
              created_at: '2025-01-10T10:00:00Z',
              is_revoked: true,
            },
          ])
        ),
        mswHttp.delete(`${API_URL}/user/tokens/1`, () => {
          revoked = true;
          return ok(null);
        })
      );
      renderApp('/settings/tokens');

      // Status shows in its column and, for phones, under the name (jsdom applies no CSS).
      expect((await screen.findAllByText('Expired')).length).toBeGreaterThan(0);
      expect(screen.getAllByText('Revoked').length).toBeGreaterThan(0);
      expect(screen.getAllByRole('button', { name: 'Revoke' })).toHaveLength(1);
      expect(screen.getByText('Sep 2, 2026')).toBeInTheDocument();
      expect(screen.queryByText(/requires BE API/)).not.toBeInTheDocument();

      await userEvent.click(screen.getByRole('button', { name: 'Revoke' }));
      const dialog = await screen.findByRole('alertdialog');
      expect(dialog).toHaveTextContent('Revoke token “ci-evaluation”?');
      await userEvent.click(within(dialog).getByRole('button', { name: 'Revoke token' }));
      await waitFor(() => expect(revoked).toBe(true));
      // The list reloads: the token stays, revoked and without an action.
      await waitFor(() =>
        expect(screen.queryByRole('button', { name: 'Revoke' })).not.toBeInTheDocument()
      );
      expect(screen.getByRole('row', { name: /ci-evaluation/ })).toHaveTextContent('Revoked');
    });

    it('builds the MCP setup commands for the picked agent and scope', async () => {
      server.use(mswHttp.get(`${API_URL}/user/tokens`, () => ok([])));
      renderApp('/settings/tokens');

      expect(
        await screen.findByText(
          'claude mcp add --scope user source-context-mcp -- uvx source-context-mcp run'
        )
      ).toBeInTheDocument();
      expect(
        screen.getByText(/config set server-url http:\/\/localhost:3000\/mcp\/v1/)
      ).toBeInTheDocument();

      await userEvent.click(screen.getByRole('tab', { name: 'Codex' }));
      expect(
        await screen.findByText('codex mcp add source-context-mcp -- uvx source-context-mcp run')
      ).toBeInTheDocument();
    });
  });

  describe('GitHub App', () => {
    it('links to the App install page when not connected', async () => {
      const installUrl = 'https://github.com/apps/source-context/installations/new?state=abc';
      server.use(
        mswHttp.get(`${API_URL}/webhooks/status`, () => ok({ is_connected: false })),
        mswHttp.get(`${API_URL}/github/installation`, () =>
          ok({ app_id: '1', app_name: 'source-context', installation_url: installUrl })
        )
      );
      renderApp('/settings/github');

      expect(
        await screen.findByRole('heading', { name: 'Connect GitHub to source-context' })
      ).toBeInTheDocument();
      expect(await screen.findByRole('link', { name: /Install GitHub App/ })).toHaveAttribute(
        'href',
        installUrl
      );
      expect(screen.queryByText(/requires BE API/)).not.toBeInTheDocument();
    });

    it('shows the connection and unlinks it', async () => {
      let unlinked = false;
      server.use(
        mswHttp.get(`${API_URL}/webhooks/status`, () =>
          ok({
            is_connected: !unlinked,
            github_username: 'an-nguyen',
            github_installation_id: 58213307,
            manage_url: 'https://github.com/settings/installations/58213307',
          })
        ),
        mswHttp.delete(`${API_URL}/webhooks/unlink`, () => {
          unlinked = true;
          return ok({ is_connected: false });
        })
      );
      renderApp('/settings/github');

      expect(await screen.findByText('@an-nguyen')).toBeInTheDocument();
      expect(screen.getByText('Installation 58213307')).toBeInTheDocument();
      expect(screen.queryByText(/requires BE API/)).not.toBeInTheDocument();
      expect(screen.getByRole('link', { name: /Manage on GitHub/ })).toHaveAttribute(
        'href',
        'https://github.com/settings/installations/58213307'
      );
      await userEvent.click(screen.getByRole('button', { name: 'Unlink' }));
      await userEvent.click(
        within(await screen.findByRole('alertdialog')).getByRole('button', { name: 'Unlink' })
      );

      expect(
        await screen.findByRole('heading', { name: 'Connect GitHub to source-context' })
      ).toBeInTheDocument();
    });
  });
});
