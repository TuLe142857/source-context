import { render } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { http as mswHttp, HttpResponse } from 'msw';
import { I18nextProvider } from 'react-i18next';
import { createMemoryRouter, RouterProvider } from 'react-router-dom';
import type { UserResponse } from '@/api/types/auth';
import type { WorkspaceResponse } from '@/api/types/workspace';
import { routes } from '@/app/routes';
import i18n from '@/i18n';
import { ThemeProvider } from '@/theme/ThemeProvider';
import { API_URL, server } from './server';

export const testUser: UserResponse = {
  id: 1,
  username: 'an.nguyen',
  email: 'an.nguyen@example.com',
  full_name: 'An Nguyễn',
  is_active: 'true',
  github_installation_id: null,
  github_username: null,
};

export const testWorkspace: WorkspaceResponse = {
  id: 7,
  workspace_name: 'source-context',
  description: 'Backend, MCP server and web app',
  owner_id: 1,
  created_at: '2026-09-02T00:00:00Z',
  updated_at: '2026-12-10T08:00:00Z',
  repo_count: 0,
  member_count: 1,
};

const ok = (data: unknown) => HttpResponse.json({ success: true, data, message: null });

/** A signed-in backend with one empty workspace. Override handlers per test with server.use(). */
export function mockSignedInBackend(): { logoutCalls: () => number } {
  let logoutCalls = 0;
  server.use(
    mswHttp.get(`${API_URL}/auth/me`, () => ok(testUser)),
    mswHttp.post(`${API_URL}/auth/logout`, () => {
      logoutCalls += 1;
      return ok(null);
    }),
    mswHttp.get(`${API_URL}/workspaces`, () => ok([testWorkspace])),
    mswHttp.get(`${API_URL}/workspaces/:id`, ({ params }) =>
      Number(params.id) === testWorkspace.id
        ? ok(testWorkspace)
        : HttpResponse.json(
            { success: false, error_code: 'RESOURCE_NOT_FOUND', message: 'not found' },
            { status: 404 }
          )
    ),
    mswHttp.get(`${API_URL}/workspaces/:id/repositories`, () => ok([])),
    mswHttp.get(`${API_URL}/workspaces/:id/members`, () =>
      ok([{ user_id: 1, workspace_id: 7, email: testUser.email, username: testUser.username }])
    ),
    mswHttp.get(`${API_URL}/workspaces/:id/indexing-jobs`, () =>
      HttpResponse.json({
        success: true,
        data: [],
        message: null,
        meta: {
          current_page: 1,
          per_page: 20,
          total_items: 0,
          total_pages: 0,
          has_next: false,
          has_prev: false,
        },
      })
    ),
    mswHttp.get(`${API_URL}/github/installation`, () =>
      HttpResponse.json(
        { success: false, error_code: 'RESOURCE_NOT_FOUND', message: 'not found' },
        { status: 404 }
      )
    )
  );
  return { logoutCalls: () => logoutCalls };
}

/** Mounts the real route table at `path` with fresh providers. */
export function renderApp(path: string) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  const view = render(
    <I18nextProvider i18n={i18n}>
      <ThemeProvider>
        <QueryClientProvider client={queryClient}>
          <RouterProvider router={router} />
        </QueryClientProvider>
      </ThemeProvider>
    </I18nextProvider>
  );
  return { ...view, router, queryClient };
}
