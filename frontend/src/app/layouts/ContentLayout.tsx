import { Outlet } from 'react-router-dom';
import { PageContainer } from '@/components/patterns/PageContainer';

/** The standard content column (workspace pages, 404). Settings has its own layout. */
export function ContentLayout() {
  return (
    <main className="flex-1">
      <PageContainer>
        <Outlet />
      </PageContainer>
    </main>
  );
}
