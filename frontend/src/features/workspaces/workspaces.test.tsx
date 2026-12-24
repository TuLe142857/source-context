import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http as mswHttp, HttpResponse } from 'msw';
import { beforeEach, describe, expect, it } from 'vitest';
import i18n from '@/i18n';
import { installMatchMedia } from '@/test/matchMedia';
import { mockSignedInBackend, renderApp, testUser, testWorkspace } from '@/test/renderApp';
import { API_URL, server } from '@/test/server';

const ok = (data: unknown) => HttpResponse.json({ success: true, data, message: null });
const shared = {
  id: 8,
  workspace_name: 'thesis-2026',
  description: 'Thesis code',
  owner_id: 99,
  created_at: '2026-10-01T00:00:00Z',
  updated_at: '2026-11-20T00:00:00Z',
  repo_count: 3,
  member_count: 12,
};

describe('workspaces', () => {
  beforeEach(async () => {
    installMatchMedia(false, 1280);
    await i18n.changeLanguage('en');
    mockSignedInBackend();
  });

  it('lists, searches and filters workspaces with their counts', async () => {
    server.use(mswHttp.get(`${API_URL}/workspaces`, () => ok([testWorkspace, shared])));
    renderApp('/workspaces');

    // The desktop table and the phone list are both in the DOM (jsdom applies no CSS).
    expect(await screen.findByText('2 workspaces')).toBeInTheDocument();
    expect(screen.getAllByRole('link', { name: 'thesis-2026' }).length).toBeGreaterThan(0);
    expect(screen.queryByText(/requires BE API/)).not.toBeInTheDocument();
    const row = screen.getAllByRole('row').find((r) => within(r).queryByText('thesis-2026'));
    expect(row && within(row).getByRole('cell', { name: '3' })).toBeInTheDocument();
    expect(row && within(row).getByRole('cell', { name: '12' })).toBeInTheDocument();
    // The phone list sums it up in one line.
    expect(screen.getByText(/^3 repositories · 12 members · updated /)).toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: 'Shared with me' }));
    expect(screen.getByText('1 workspace')).toBeInTheDocument();
    expect(screen.queryByText('Backend, MCP server and web app')).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: 'All' }));
    await userEvent.type(screen.getByRole('searchbox', { name: 'Search workspaces' }), 'nothing');
    expect(screen.getByText('No workspace matches “nothing”.')).toBeInTheDocument();
  });

  it('shows the empty state and creates a workspace', async () => {
    let body: unknown = null;
    server.use(
      mswHttp.get(`${API_URL}/workspaces`, () => ok([])),
      mswHttp.post(`${API_URL}/workspaces`, async ({ request }) => {
        body = await request.json();
        return ok({ ...testWorkspace, id: 7 });
      })
    );
    const { router } = renderApp('/workspaces');

    expect(await screen.findByText('No workspaces yet')).toBeInTheDocument();
    await userEvent.click(screen.getAllByRole('button', { name: 'New workspace' })[0]);
    const dialog = await screen.findByRole('dialog');
    await userEvent.click(within(dialog).getByRole('button', { name: 'Create workspace' }));
    expect(await within(dialog).findByText('This field is required.')).toBeInTheDocument();

    await userEvent.type(within(dialog).getByLabelText('Workspace name'), 'source-context');
    await userEvent.click(within(dialog).getByRole('button', { name: 'Create workspace' }));

    await waitFor(() => expect(router.state.location.pathname).toBe('/workspaces/7/repositories'));
    expect(body).toEqual({ workspace_name: 'source-context', description: null });
  });

  it('links a pending GitHub installation only when Link is clicked, and clears the URL', async () => {
    let linkCalls = 0;
    server.use(
      mswHttp.post(`${API_URL}/webhooks/link`, () => {
        linkCalls += 1;
        return ok(null);
      })
    );
    const { router } = renderApp('/workspaces?pending_installation_id=58213307');

    expect(await screen.findByText(/installation #58213307/)).toBeInTheDocument();
    await waitFor(() => expect(router.state.location.search).toBe(''));
    expect(linkCalls).toBe(0);

    await userEvent.click(screen.getByRole('button', { name: 'Link' }));
    expect(await screen.findByText('GitHub App connected.')).toBeInTheDocument();
    expect(linkCalls).toBe(1);
  });

  it('keeps ?github_connected through the redirect to the Repositories tab', async () => {
    renderApp('/workspaces/7?github_connected=true');
    expect(await screen.findByText('GitHub App connected.')).toBeInTheDocument();
  });

  it('deletes a workspace only after its name is typed', async () => {
    let deleted = false;
    server.use(
      mswHttp.delete(`${API_URL}/workspaces/7`, () => {
        deleted = true;
        return ok(null);
      })
    );
    const { router } = renderApp('/workspaces/7/overview');

    expect(await screen.findByText('Created Sep 2, 2026')).toBeInTheDocument();
    await userEvent.click(await screen.findByRole('button', { name: 'Delete workspace…' }));
    const dialog = await screen.findByRole('alertdialog');
    const submit = within(dialog).getByRole('button', { name: 'Delete workspace' });
    expect(submit).toBeDisabled();

    await userEvent.type(within(dialog).getByRole('textbox'), 'source-context');
    expect(submit).toBeEnabled();
    await userEvent.click(submit);

    await waitFor(() => expect(router.state.location.pathname).toBe('/workspaces'));
    expect(deleted).toBe(true);
  });

  it('hides the danger zone from members who are not the owner', async () => {
    server.use(
      mswHttp.get(`${API_URL}/workspaces/7`, () => ok({ ...testWorkspace, owner_id: 99 }))
    );
    renderApp('/workspaces/7/overview');

    expect(await screen.findByRole('heading', { name: 'Details' })).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: 'Danger zone' })).not.toBeInTheDocument();
  });

  it('lets a member leave, but never removes the owner', async () => {
    server.use(
      mswHttp.get(`${API_URL}/workspaces/7`, () => ok({ ...testWorkspace, owner_id: 99 })),
      mswHttp.get(`${API_URL}/workspaces/7/members`, () =>
        ok([
          { user_id: 99, email: 'owner@example.com', username: 'owner', full_name: 'Owner' },
          {
            user_id: testUser.id,
            email: testUser.email,
            username: testUser.username,
            full_name: testUser.full_name,
          },
        ])
      ),
      mswHttp.delete(`${API_URL}/workspaces/7/members/${testUser.id}`, () => ok(null))
    );
    const { router } = renderApp('/workspaces/7/members');

    const removeButtons = await screen.findAllByRole('button', { name: 'Remove from workspace' });
    expect(removeButtons).toHaveLength(1);
    await userEvent.click(removeButtons[0]);
    const dialog = await screen.findByRole('alertdialog');
    expect(dialog).toHaveTextContent('Leave source-context?');
    await userEvent.click(within(dialog).getByRole('button', { name: 'Leave workspace' }));

    await waitFor(() => expect(router.state.location.pathname).toBe('/workspaces'));
  });

  it('validates the member email before adding', async () => {
    renderApp('/workspaces/7/members');
    await userEvent.type(await screen.findByLabelText('Email'), 'not-an-email');
    await userEvent.click(screen.getByRole('button', { name: 'Add' }));
    expect(await screen.findByText('Enter a valid email address.')).toBeInTheDocument();
  });
});
