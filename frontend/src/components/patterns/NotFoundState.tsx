import { ArrowLeft } from 'lucide-react';
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { Button } from '@/components/ui/button';

/** 404 block (canvas: States · 404). Defaults to "page not found". */
export function NotFoundState({ title, description }: { title?: string; description?: string }) {
  const { t } = useTranslation();
  return (
    <div className="flex flex-col items-start gap-3 px-2 py-6">
      <span className="text-small text-muted">{t('notFound.code')}</span>
      <h1 className="text-lg font-semibold">{title ?? t('notFound.title')}</h1>
      <p className="max-w-105 text-muted">{description ?? t('notFound.description')}</p>
      <Button asChild>
        <Link to="/workspaces">
          <ArrowLeft aria-hidden />
          {t('notFound.back')}
        </Link>
      </Button>
    </div>
  );
}
