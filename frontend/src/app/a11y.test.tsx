import axe from 'axe-core';
import { screen } from '@testing-library/react';
import { http as mswHttp, HttpResponse } from 'msw';
import { beforeEach, describe, expect, it } from 'vitest';
import i18n from '@/i18n';
import { installMatchMedia } from '@/test/matchMedia';
import { mockSignedInBackend, renderApp } from '@/test/renderApp';
import { API_URL, server } from '@/test/server';

const ok = (data: unknown) => HttpResponse.json({ success: true, data, message: null });

const repository = {
  id: 10,
  workspace_id: 7,
  name: 'ptit-lab/backend',
  git_url: 'https://github.com/ptit-lab/backend',
  branch_name: 'main',
  head_commit_sha: 'a1c9e2f0000',
  auto_index: true,
  index_status: 'INDEXED',
  created_at: '2026-09-02T00:00:00Z',
  latest_job: null,
  projects: [{ id: 1, repo_id: 10, path: 'backend/', language: 'python', index_status: 'INDEXED' }],
};

/** axe-core on the rendered page. Colour contrast needs real layout (see contrast.test.ts). */
async function violations(): Promise<string[]> {
  const result = await axe.run(document.body, {
    rules: { 'color-contrast': { enabled: false }, region: { enabled: false } },
  });
  return result.violations.map(
    (v) => `${v.id}: ${v.help} → ${v.nodes.map((n) => n.target.join(' ')).join(', ')}`
  );
}

const pages: { path: string; ready: () => Promise<unknown> }[] = [
  { path: '/login', ready: () => screen.findByRole('heading', { name: 'Sign in' }) },
  { path: '/register', ready: () => screen.findByRole('heading', { name: 'Create an account' }) },
  {
    path: '/forgot-password',
    ready: () => screen.findByRole('heading', { name: 'Forgot password' }),
  },
  { path: '/workspaces', ready: () => screen.findByText('1 workspace') },
  {
    path: '/workspaces/7/overview',
    ready: () => screen.findByRole('heading', { name: 'Details' }),
  },
  { path: '/workspaces/7/repositories', ready: () => screen.findByRole('article') },
  {
    path: '/workspaces/7/members',
    ready: () => screen.findByRole('heading', { name: '1 member' }),
  },
  { path: '/workspaces/7/indexing', ready: () => screen.findByText('No indexing runs yet') },
  { path: '/settings/account', ready: () => screen.findByRole('heading', { name: 'Password' }) },
  { path: '/settings/tokens', ready: () => screen.findByText('No tokens yet') },
  { path: '/settings/github', ready: () => screen.findByRole('heading', { name: 'How it works' }) },
  { path: '/nowhere', ready: () => screen.findByRole('heading', { name: 'Page not found' }) },
];

describe('accessibility (axe)', () => {
  beforeEach(async () => {
    installMatchMedia(false, 1280);
    await i18n.changeLanguage('en');
    mockSignedInBackend();
    server.use(
      mswHttp.get(`${API_URL}/workspaces/7/repositories`, () => ok([repository])),
      mswHttp.get(`${API_URL}/user/tokens`, () => ok([])),
      mswHttp.get(`${API_URL}/webhooks/status`, () => ok({ is_connected: false }))
    );
  });

  for (const page of pages) {
    it(`${page.path} has no violations`, async () => {
      renderApp(page.path);
      await page.ready();
      expect(await violations()).toEqual([]);
    });
  }
});
