import { Navigate, type RouteObject } from 'react-router-dom';
import { AppLayout } from '@/app/layouts/AppLayout';
import { ContentLayout } from '@/app/layouts/ContentLayout';
import { SettingsLayout } from '@/app/layouts/SettingsLayout';
import { NavigateKeepSearch } from '@/app/NavigateKeepSearch';
import { RouteErrorPage } from '@/app/RouteErrorPage';
import type { RouteHandle } from '@/app/routeHandle';
import { NotFoundState } from '@/components/patterns/NotFoundState';
import { ForgotPasswordPage } from '@/features/auth/pages/ForgotPasswordPage';
import { LoginPage } from '@/features/auth/pages/LoginPage';
import { RegisterPage } from '@/features/auth/pages/RegisterPage';
import { ProtectedRoute } from '@/features/auth/ProtectedRoute';
import { AccountSettingsPage } from '@/features/settings/AccountSettingsPage';
import { GitHubSettingsPage } from '@/features/settings/GitHubSettingsPage';
import { TokensSettingsPage } from '@/features/settings/TokensSettingsPage';
import { WorkspaceIndexingTab } from '@/features/workspaces/WorkspaceIndexingTab';
import { WorkspaceLayout } from '@/features/workspaces/WorkspaceLayout';
import { WorkspaceMembersTab } from '@/features/workspaces/WorkspaceMembersTab';
import { WorkspaceName } from '@/features/workspaces/WorkspaceName';
import { WorkspaceListPage } from '@/features/workspaces/pages/WorkspaceListPage';
import { WorkspaceOverviewTab } from '@/features/workspaces/WorkspaceOverviewTab';
import { WorkspaceRepositoriesTab } from '@/features/workspaces/WorkspaceRepositoriesTab';

const crumb = (handle: RouteHandle['crumb']): RouteHandle => ({ crumb: handle });

/** Living style guide (DESIGN.md), dev builds only; the chunk is not part of production builds. */
const devRoutes: RouteObject[] = import.meta.env.DEV
  ? [
      {
        path: '/_ds',
        lazy: async () => ({
          Component: (await import('@/dev/DesignSystemPage')).DesignSystemPage,
        }),
      },
    ]
  : [];

/** Route table (requirements §6.1). Kept apart from the browser router so tests can mount it. */
export const routes: RouteObject[] = [
  ...devRoutes,
  { path: '/login', element: <LoginPage /> },
  { path: '/register', element: <RegisterPage /> },
  { path: '/forgot-password', element: <ForgotPasswordPage /> },
  {
    element: <ProtectedRoute />,
    errorElement: <RouteErrorPage />,
    children: [
      {
        element: <AppLayout />,
        children: [
          {
            // Errors below keep the header: the boundary sits inside the app layout.
            errorElement: <RouteErrorPage />,
            children: [
              {
                element: <ContentLayout />,
                children: [
                  { index: true, element: <Navigate to="/workspaces" replace /> },
                  {
                    path: 'workspaces',
                    handle: crumb(() => ({ labelKey: 'nav.workspaces', to: '/workspaces' })),
                    children: [
                      { index: true, element: <WorkspaceListPage /> },
                      {
                        path: ':workspaceId',
                        element: <WorkspaceLayout />,
                        handle: crumb((params) => ({
                          label: <WorkspaceName id={Number(params.workspaceId)} />,
                          to: `/workspaces/${params.workspaceId}`,
                        })),
                        children: [
                          { index: true, element: <NavigateKeepSearch to="repositories" /> },
                          { path: 'overview', element: <WorkspaceOverviewTab /> },
                          { path: 'repositories', element: <WorkspaceRepositoriesTab /> },
                          { path: 'members', element: <WorkspaceMembersTab /> },
                          { path: 'indexing', element: <WorkspaceIndexingTab /> },
                        ],
                      },
                    ],
                  },
                  { path: '*', element: <NotFoundState /> },
                ],
              },
              {
                path: 'settings',
                element: <SettingsLayout />,
                handle: crumb(() => ({ labelKey: 'nav.settings', to: '/settings' })),
                children: [
                  { index: true, element: <Navigate to="account" replace /> },
                  {
                    path: 'account',
                    element: <AccountSettingsPage />,
                    handle: crumb(() => ({ labelKey: 'nav.account' })),
                  },
                  {
                    path: 'tokens',
                    element: <TokensSettingsPage />,
                    handle: crumb(() => ({ labelKey: 'nav.tokens' })),
                  },
                  {
                    path: 'github',
                    element: <GitHubSettingsPage />,
                    handle: crumb(() => ({ labelKey: 'nav.github' })),
                  },
                  // Old route, merged into the account page.
                  { path: 'password', element: <Navigate to="/settings/account" replace /> },
                ],
              },
            ],
          },
        ],
      },
    ],
  },
];
