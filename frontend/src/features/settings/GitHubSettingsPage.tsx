import { useTranslation } from 'react-i18next';
import { EmptyState } from '@/components/patterns/EmptyState';
import { GitHubIcon } from '@/components/patterns/GitHubIcon';
import { PageHeader } from '@/components/patterns/PageHeader';

/** `/settings/github`: placeholder until the GitHub App page is built in Phase 4. */
export function GitHubSettingsPage() {
  const { t } = useTranslation();
  return (
    <>
      <PageHeader title={t('nav.github')} />
      <EmptyState
        icon={<GitHubIcon />}
        title={t('placeholder.title')}
        description={t('placeholder.description')}
      />
    </>
  );
}
