import { useState, type ReactNode } from 'react';
import { Check, ExternalLink } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { BeApiTag } from '@/components/patterns/BeApiTag';
import { ConfirmDeleteDialog } from '@/components/patterns/ConfirmDeleteDialog';
import { Delayed } from '@/components/patterns/Delayed';
import { GitHubIcon } from '@/components/patterns/GitHubIcon';
import { LoadError } from '@/components/patterns/LoadError';
import { PageHeader } from '@/components/patterns/PageHeader';
import { PageSkeleton } from '@/components/patterns/PageSkeleton';
import { StatusLabel } from '@/components/patterns/StatusLabel';
import { Button } from '@/components/ui/button';
import { Pill } from '@/components/ui/pill';
import type { StatusTone } from '@/components/ui/status-dot';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table';
import {
  useGitHubInstallationQuery,
  useGitHubStatusQuery,
  useUnlinkGitHubMutation,
} from '@/features/github/useGitHub';
import { formatDate, formatRelativeTime } from '@/lib/format';
import { notify } from '@/lib/notify';
import { useErrorMessage } from '@/lib/useErrorMessage';
import { mockGitHubConnection, type MockWebhookResult } from '@/mocks/beApi';

const resultTone: Record<MockWebhookResult, StatusTone> = {
  indexed: 'ok',
  indexing: 'accent',
  autoOff: 'warn',
  skipped: 'none',
};

function Fact({ label, field, children }: { label: string; field: string; children: ReactNode }) {
  return (
    <div className="min-w-0">
      <dt className="flex flex-wrap items-center gap-1.5 text-small text-muted">
        {label}
        <BeApiTag field={field} />
      </dt>
      <dd className="font-medium">{children}</dd>
    </div>
  );
}

function Connected({
  username,
  installationId,
  manageUrl,
}: {
  username: string | null | undefined;
  installationId: number | null | undefined;
  manageUrl: string | null | undefined;
}) {
  const { t } = useTranslation('settings');
  const unlink = useUnlinkGitHubMutation();
  const [unlinkOpen, setUnlinkOpen] = useState(false);
  const mock = mockGitHubConnection();

  return (
    <>
      <section
        aria-label={t('github.connection')}
        className="flex flex-col gap-5 rounded-card border bg-surface p-6 max-md:p-4"
      >
        <div className="flex flex-wrap items-center gap-3">
          <span className="inline-flex size-10 items-center justify-center rounded-full bg-subtle">
            <GitHubIcon size={18} />
          </span>
          <div className="min-w-0 flex-1">
            <p className="font-semibold">{username ? `@${username}` : '—'}</p>
            <p className="flex flex-wrap items-center gap-1.5 text-small text-muted">
              {t('github.personal')} · {t('github.installation', { id: installationId ?? '—' })}
              <BeApiTag field="account_type" />
            </p>
          </div>
          <StatusLabel tone="ok">{t('github.connected')}</StatusLabel>
        </div>
        <dl className="grid grid-cols-3 gap-x-6 gap-y-4 border-y py-4 max-md:grid-cols-1">
          <Fact label={t('github.access')} field="repository_count">
            {t('github.accessValue', { count: mock.repositoryCount })}
          </Fact>
          <Fact label={t('github.since')} field="connected_at">
            {formatDate(mock.connectedAt)}
          </Fact>
          <Fact label={t('github.lastEvent')} field="last_event_at">
            {formatRelativeTime(mock.lastEventAt)}
          </Fact>
        </dl>
        <div className="flex flex-wrap items-center gap-3">
          {manageUrl && (
            <Button variant="primary" asChild>
              <a href={manageUrl} target="_blank" rel="noreferrer">
                {t('github.manage')}
                <ExternalLink aria-hidden />
              </a>
            </Button>
          )}
          <span className="min-w-0 flex-1 text-small text-muted">{t('github.manageHint')}</span>
          <Button onClick={() => setUnlinkOpen(true)}>{t('github.unlink')}</Button>
        </div>
      </section>

      <section aria-labelledby="gh-activity" className="flex flex-col gap-3">
        <div>
          <h2 id="gh-activity" className="flex flex-wrap items-center gap-2 text-h2">
            {t('github.activity')}
            <BeApiTag field="webhook events" />
          </h2>
          <p className="mt-1 text-muted">{t('github.activitySubtitle')}</p>
        </div>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className="max-md:hidden">{t('github.columns.time')}</TableHead>
              <TableHead>{t('github.columns.repository')}</TableHead>
              <TableHead className="max-md:hidden">{t('github.columns.branch')}</TableHead>
              <TableHead className="max-xl:hidden">{t('github.columns.commit')}</TableHead>
              <TableHead>{t('github.columns.result')}</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {mock.events.map((event) => (
              <TableRow key={event.id}>
                <TableCell className="whitespace-nowrap text-muted max-md:hidden">
                  {formatRelativeTime(event.at)}
                </TableCell>
                <TableCell>
                  <div className="[overflow-wrap:anywhere] md:whitespace-nowrap">
                    {event.repository}
                  </div>
                  <div className="text-small text-muted md:hidden">
                    {event.branch} · {formatRelativeTime(event.at)}
                  </div>
                </TableCell>
                <TableCell className="max-md:hidden">
                  <Pill>{event.branch}</Pill>
                </TableCell>
                <TableCell className="font-mono text-muted max-xl:hidden">{event.commit}</TableCell>
                <TableCell>
                  <StatusLabel tone={resultTone[event.result]} className="whitespace-normal">
                    {t(`github.results.${event.result}`)}
                  </StatusLabel>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
        <p className="text-small text-muted">{t('github.note')}</p>
      </section>

      <ConfirmDeleteDialog
        open={unlinkOpen}
        onOpenChange={setUnlinkOpen}
        title={t('github.unlinkTitle')}
        description={t('github.unlinkDescription')}
        confirmLabel={t('github.unlinkSubmit')}
        pending={unlink.isPending}
        onConfirm={() =>
          unlink.mutate(undefined, {
            onSuccess: () => {
              notify.success(t('github.unlinked'));
              setUnlinkOpen(false);
            },
            onError: (error) => notify.error(error),
          })
        }
      />
    </>
  );
}

function Setup() {
  const { t } = useTranslation('settings');
  const errorMessage = useErrorMessage();
  const installation = useGitHubInstallationQuery();
  const installUrl = installation.data?.installation_url;
  const steps = (['s1', 's2', 's3'] as const).map((key, index) => ({
    n: String(index + 1).padStart(2, '0'),
    title: t(`github.steps.${key}`),
    description: t(`github.steps.${key}d`),
  }));

  return (
    <>
      <section
        aria-labelledby="gh-connect"
        className="flex flex-col gap-5 rounded-card border bg-surface p-6 max-md:p-4"
      >
        <div className="flex items-center gap-3">
          <span className="inline-flex size-10 items-center justify-center rounded-full bg-subtle">
            <GitHubIcon size={18} />
          </span>
          <StatusLabel tone="none">{t('github.notConnected')}</StatusLabel>
        </div>
        <div>
          <h2 id="gh-connect" className="text-h2">
            {t('github.setupTitle')}
          </h2>
          <p className="mt-1 max-w-150 text-muted">{t('github.setupLead')}</p>
        </div>
        <ul className="flex flex-col gap-2">
          {(['b1', 'b2', 'b3'] as const).map((key) => (
            <li key={key} className="flex gap-2">
              <Check aria-hidden className="mt-0.5 size-4 flex-none text-ok" />
              <span>{t(`github.benefits.${key}`)}</span>
            </li>
          ))}
        </ul>
        <div className="flex flex-wrap items-center gap-3">
          {installUrl ? (
            <Button variant="primary" asChild>
              <a href={installUrl}>
                {t('github.install')}
                <ExternalLink aria-hidden />
              </a>
            </Button>
          ) : (
            <Button variant="primary" disabled>
              {t('github.install')}
              <ExternalLink aria-hidden />
            </Button>
          )}
          {installation.isError && (
            <span role="alert" className="text-small text-err">
              {errorMessage(installation.error)}
            </span>
          )}
          <span className="text-small text-muted">{t('github.installHint')}</span>
        </div>
      </section>

      <section aria-labelledby="gh-how" className="flex flex-col gap-3">
        <h2 id="gh-how" className="text-h2">
          {t('github.how')}
        </h2>
        <ol className="grid grid-cols-3 gap-3 max-md:grid-cols-1">
          {steps.map((step) => (
            <li key={step.n} className="flex flex-col gap-1 rounded-table border bg-surface p-4">
              <span className="text-small text-muted">{step.n}</span>
              <span className="font-semibold">{step.title}</span>
              <span className="text-muted">{step.description}</span>
            </li>
          ))}
        </ol>
        <p className="text-small text-muted">{t('github.setupNote')}</p>
      </section>
    </>
  );
}

/** `/settings/github` (canvas: GitHubApp when connected, GitHubAppSetup when not). */
export function GitHubSettingsPage() {
  const { t } = useTranslation('settings');
  const status = useGitHubStatusQuery();

  let body;
  if (status.isError) {
    body = (
      <LoadError
        title={t('github.loadError')}
        error={status.error}
        onRetry={() => void status.refetch()}
        retrying={status.isFetching}
      />
    );
  } else if (!status.data) {
    body = (
      <Delayed>
        <PageSkeleton />
      </Delayed>
    );
  } else if (status.data.is_connected) {
    body = (
      <Connected
        username={status.data.github_username}
        installationId={status.data.github_installation_id}
        manageUrl={status.data.manage_url}
      />
    );
  } else {
    body = <Setup />;
  }

  return (
    <>
      <PageHeader title={t('github.title')} description={t('github.subtitle')} />
      {body}
    </>
  );
}
