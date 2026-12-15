import { ArrowLeft, RefreshCw } from 'lucide-react';
import { isRouteErrorResponse, Link, useRouteError } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { Banner } from '@/components/patterns/Banner';
import { NotFoundState } from '@/components/patterns/NotFoundState';
import { PageContainer } from '@/components/patterns/PageContainer';
import { Button } from '@/components/ui/button';

/** Route error boundary: an unexpected render/loader error replaces the page, not the app. */
export function RouteErrorPage() {
  const { t } = useTranslation();
  const error = useRouteError();

  return (
    <main className="flex-1">
      <PageContainer>
        {isRouteErrorResponse(error) && error.status === 404 ? (
          <NotFoundState />
        ) : (
          <Banner
            tone="err"
            actions={
              <>
                <Button size="sm" onClick={() => window.location.reload()}>
                  <RefreshCw aria-hidden />
                  {t('routeError.reload')}
                </Button>
                <Button size="sm" variant="ghost" asChild>
                  <Link to="/workspaces">
                    <ArrowLeft aria-hidden />
                    {t('notFound.back')}
                  </Link>
                </Button>
              </>
            }
          >
            <p className="font-semibold">{t('routeError.title')}</p>
            <p className="text-muted">{t('routeError.description')}</p>
          </Banner>
        )}
      </PageContainer>
    </main>
  );
}
