import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http as mswHttp, HttpResponse } from 'msw';
import { beforeEach, describe, expect, it } from 'vitest';
import type { IndexingJobResponse } from '@/api/types/indexing';
import type { RepositoryResponse } from '@/api/types/repository';
import i18n from '@/i18n';
import { installMatchMedia } from '@/test/matchMedia';
import { mockSignedInBackend, renderApp } from '@/test/renderApp';
import { API_URL, server } from '@/test/server';

const ok = (data: unknown) => HttpResponse.json({ success: true, data, message: null });

const failedJob: IndexingJobResponse = {
  id: 130,
  repo_id: 11,
  commit_sha: 'e33f0a1aaaaaaaa',
  status: 'FAILED',
  progress_pct: 40,
  error_message: 'Parser crashed on docs/index.ts',
  created_at: '2026-12-10T08:00:00Z',
  updated_at: '2026-12-10T08:05:00Z',
};

const backend: RepositoryResponse = {
  id: 10,
  workspace_id: 7,
  name: 'ptit-lab/backend',
  git_url: 'https://github.com/ptit-lab/backend',
  branch_name: 'main',
  head_commit_sha: 'a1c9e2fbbbbbbbb',
  auto_index: false,
  index_status: 'OUTDATED',
  created_at: '2026-12-01T00:00:00Z',
  latest_job: null,
  projects: [
    {
      id: 100,
      repo_id: 10,
      path: 'backend/',
      language: 'python',
      index_status: 'OUTDATED',
      indexed_commit_sha: '3b7e1c0cccc',
    },
  ],
};

const docs: RepositoryResponse = {
  ...backend,
  id: 11,
  name: 'ptit-lab/docs-site',
  git_url: 'https://github.com/ptit-lab/docs-site',
  index_status: 'FAILED',
  latest_job: failedJob,
  projects: [],
};

describe('repositories', () => {
  beforeEach(async () => {
    installMatchMedia(false, 1280);
    await i18n.changeLanguage('en');
    mockSignedInBackend();
    server.use(mswHttp.get(`${API_URL}/workspaces/7/repositories`, () => ok([backend, docs])));
  });

  it('shows each tracked branch with its status, projects and counts', async () => {
    renderApp('/workspaces/7/repositories');

    const card = await screen.findByRole('article', { name: 'ptit-lab/backend · main' });
    expect(
      within(card).getByText('Outdated', { selector: '[data-slot=badge]' })
    ).toBeInTheDocument();
    expect(within(card).getByText('backend/')).toBeInTheDocument();
    expect(within(card).getByText('· indexed at 3b7e1c0')).toBeInTheDocument();
    expect(screen.getByText('1 outdated')).toBeInTheDocument();
    expect(screen.getByText('1 failed')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Index outdated' })).toBeInTheDocument();
    // No project: indexing is not possible yet.
    const docsCard = screen.getByRole('article', { name: 'ptit-lab/docs-site · main' });
    expect(
      within(docsCard).getByText('No projects yet. Add a folder to index to get started.')
    ).toBeInTheDocument();
  });

  it('indexes an outdated repository and toggles auto-index', async () => {
    let indexBody: unknown = 'none';
    let patchBody: unknown = null;
    server.use(
      mswHttp.post(`${API_URL}/repositories/10/indexing-jobs`, async ({ request }) => {
        indexBody = await request.json().catch(() => null);
        return ok({ ...failedJob, id: 131, repo_id: 10, status: 'PROCESSING' });
      }),
      mswHttp.patch(`${API_URL}/repositories/10`, async ({ request }) => {
        patchBody = await request.json();
        return ok({ ...backend, auto_index: true });
      })
    );
    renderApp('/workspaces/7/repositories');
    const card = await screen.findByRole('article', { name: 'ptit-lab/backend · main' });

    await userEvent.click(within(card).getByRole('button', { name: 'Index' }));
    await waitFor(() => expect(indexBody).not.toBe('none'));

    await userEvent.click(within(card).getByRole('switch', { name: 'Auto-index' }));
    await waitFor(() => expect(patchBody).toEqual({ auto_index: true }));
  });

  it('shows the error of a failed run and re-indexes from there', async () => {
    let reindexBody: unknown = null;
    server.use(
      mswHttp.post(`${API_URL}/repositories/11/indexing-jobs`, async ({ request }) => {
        reindexBody = await request.json();
        return ok({ ...failedJob, id: 132, status: 'PROCESSING' });
      })
    );
    renderApp('/workspaces/7/repositories');
    const card = await screen.findByRole('article', { name: 'ptit-lab/docs-site · main' });

    await userEvent.click(within(card).getByRole('button', { name: 'View error' }));
    const dialog = await screen.findByRole('dialog', { name: 'Indexing failed' });
    expect(dialog).toHaveTextContent('Parser crashed on docs/index.ts');
    expect(dialog).toHaveTextContent('stopped at 40%');

    await userEvent.click(within(dialog).getByRole('button', { name: 'Re-index' }));
    await waitFor(() => expect(reindexBody).toEqual({ force: true }));
  });

  it('adds a project with a path and a language', async () => {
    let body: unknown = null;
    server.use(
      mswHttp.post(`${API_URL}/repositories/11/projects`, async ({ request }) => {
        body = await request.json();
        return ok({
          id: 101,
          repo_id: 11,
          path: 'docs/',
          language: 'typescript',
          index_status: 'UNINDEXED',
        });
      })
    );
    renderApp('/workspaces/7/repositories');
    const card = await screen.findByRole('article', { name: 'ptit-lab/docs-site · main' });

    await userEvent.click(within(card).getByRole('button', { name: 'Add project' }));
    const dialog = await screen.findByRole('dialog', { name: 'Add project' });
    await userEvent.type(within(dialog).getByLabelText('Path'), 'docs/');
    await userEvent.click(within(dialog).getByRole('combobox', { name: 'Language' }));
    await userEvent.click(await screen.findByRole('option', { name: 'typescript' }));
    await userEvent.click(within(dialog).getByRole('button', { name: 'Add project' }));

    await waitFor(() => expect(body).toEqual({ path: 'docs/', language: 'typescript' }));
  });

  it('adds a repository in two steps, with already tracked branches disabled', async () => {
    let body: unknown = null;
    server.use(
      mswHttp.get(`${API_URL}/github/branches`, () =>
        ok({
          git_url: 'https://github.com/ptit-lab/backend',
          owner: 'ptit-lab',
          repo_name: 'backend',
          default_branch: 'main',
          branches: ['main', 'develop'],
        })
      ),
      mswHttp.post(`${API_URL}/workspaces/7/repositories`, async ({ request }) => {
        body = await request.json();
        return ok({ ...backend, id: 12, branch_name: 'develop' });
      })
    );
    renderApp('/workspaces/7/repositories');

    await userEvent.click(await screen.findByRole('button', { name: 'Add repository' }));
    const dialog = await screen.findByRole('dialog');
    await userEvent.type(within(dialog).getByLabelText('GitHub URL'), 'not a url');
    await userEvent.click(within(dialog).getByRole('button', { name: 'Continue' }));
    expect(await within(dialog).findByText(/Enter a GitHub repository URL/)).toBeInTheDocument();

    await userEvent.clear(within(dialog).getByLabelText('GitHub URL'));
    await userEvent.type(
      within(dialog).getByLabelText('GitHub URL'),
      'https://github.com/ptit-lab/backend'
    );
    await userEvent.click(within(dialog).getByRole('button', { name: 'Continue' }));

    const main = await within(dialog).findByRole('radio', { name: /main/ });
    expect(main).toBeDisabled();
    const develop = within(dialog).getByRole('radio', { name: /develop/ });
    expect(develop).toBeChecked();

    await userEvent.click(within(dialog).getByRole('button', { name: 'Add repository' }));
    await waitFor(() =>
      expect(body).toEqual({
        git_url: 'https://github.com/ptit-lab/backend',
        branch_name: 'develop',
      })
    );
  });

  it('pages through the indexing history', async () => {
    const meta = (page: number) => ({
      current_page: page,
      per_page: 20,
      total_items: 21,
      total_pages: 2,
      has_next: page === 1,
      has_prev: page === 2,
    });
    server.use(
      mswHttp.get(`${API_URL}/workspaces/7/indexing-jobs`, ({ request }) => {
        const page = Number(new URL(request.url).searchParams.get('page') ?? '1');
        const items =
          page === 1
            ? [{ ...failedJob, id: 140 }]
            : [{ ...failedJob, id: 120, status: 'SUCCESS', progress_pct: 100 }];
        return HttpResponse.json({ success: true, data: items, message: null, meta: meta(page) });
      })
    );
    renderApp('/workspaces/7/indexing');

    expect(await screen.findByText('#140')).toBeInTheDocument();
    expect(screen.getByText('1–1 of 21 jobs')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Previous page' })).toBeDisabled();

    await userEvent.click(screen.getByRole('button', { name: 'Next page' }));
    expect(await screen.findByText('#120')).toBeInTheDocument();
    expect(screen.getByText('Succeeded')).toBeInTheDocument();
  });
});
