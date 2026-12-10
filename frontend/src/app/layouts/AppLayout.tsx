import { Suspense } from 'react';
import { Link, Outlet } from 'react-router-dom';
import { Delayed } from '@/components/patterns/Delayed';
import { Logo } from '@/components/patterns/Logo';
import { PageContainer } from '@/components/patterns/PageContainer';
import { PageSkeleton } from '@/components/patterns/PageSkeleton';
import { Breadcrumbs } from './Breadcrumbs';
import { UserMenu } from './UserMenu';

/**
 * Signed-in shell (DESIGN.md §5): sticky 57px header with logo · breadcrumb · avatar menu.
 * Theme and language live in the avatar menu, never in the header itself.
 */
export function AppLayout() {
  return (
    <div className="flex min-h-screen flex-col">
      <header className="sticky top-0 z-30 border-b bg-surface">
        <div className="mx-auto flex min-h-10 max-w-content flex-wrap items-center gap-x-6 gap-y-3 px-6 py-2.5 max-lg:px-4">
          <Link to="/workspaces" className="text-fg no-underline">
            <Logo />
          </Link>
          <Breadcrumbs />
          <UserMenu />
        </div>
      </header>
      <Suspense
        fallback={
          <main className="flex-1">
            <PageContainer>
              <Delayed>
                <PageSkeleton />
              </Delayed>
            </PageContainer>
          </main>
        }
      >
        <Outlet />
      </Suspense>
    </div>
  );
}
