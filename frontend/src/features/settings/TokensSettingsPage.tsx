import { useState } from 'react';
import { KeyRound, Plus, ShieldCheck } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import type { PATCreateResponse, PATResponse } from '@/api/types/tokens';
import { BeApiTag } from '@/components/patterns/BeApiTag';
import { CodeBlock } from '@/components/patterns/CodeBlock';
import { ConfirmDeleteDialog } from '@/components/patterns/ConfirmDeleteDialog';
import { Delayed } from '@/components/patterns/Delayed';
import { EmptyState } from '@/components/patterns/EmptyState';
import { LoadError } from '@/components/patterns/LoadError';
import { PageHeader } from '@/components/patterns/PageHeader';
import { PageSkeleton } from '@/components/patterns/PageSkeleton';
import { StatusLabel } from '@/components/patterns/StatusLabel';
import { Button } from '@/components/ui/button';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table';
import { CreateTokenDialog } from '@/features/tokens/components/CreateTokenDialog';
import { McpGuide } from '@/features/tokens/components/McpGuide';
import { usePatsQuery, useRevokePatMutation } from '@/features/tokens/useTokens';
import { formatDate, formatRelativeTime } from '@/lib/format';
import { notify } from '@/lib/notify';
import { mockTokenCreatedAt } from '@/mocks/beApi';

type TokenStatus = 'active' | 'expired' | 'revoked';

function expiresAt(token: PATResponse): string | null {
  return token.expires_at ?? token.expired_at ?? null;
}

function statusOf(token: PATResponse, now = Date.now()): TokenStatus {
  if (token.is_revoked) return 'revoked';
  const expiry = expiresAt(token);
  return expiry && new Date(expiry).getTime() <= now ? 'expired' : 'active';
}

const statusTone = { active: 'ok', expired: 'warn', revoked: 'none' } as const;

/** `/settings/tokens` (canvas: Tokens): tokens, the one-time reveal and the MCP setup guide. */
export function TokensSettingsPage() {
  const { t } = useTranslation('settings');
  const query = usePatsQuery();
  const revoke = useRevokePatMutation();
  const [createOpen, setCreateOpen] = useState(false);
  const [created, setCreated] = useState<PATCreateResponse | null>(null);
  const [revoking, setRevoking] = useState<PATResponse | null>(null);

  const createButton = (
    <Button variant="primary" onClick={() => setCreateOpen(true)}>
      <Plus aria-hidden />
      {t('tokens.create')}
    </Button>
  );

  let table;
  if (query.isError) {
    table = (
      <LoadError
        title={t('tokens.title')}
        error={query.error}
        onRetry={() => void query.refetch()}
        retrying={query.isFetching}
      />
    );
  } else if (!query.data) {
    table = (
      <Delayed>
        <PageSkeleton />
      </Delayed>
    );
  } else if (query.data.length === 0) {
    table = (
      <EmptyState
        icon={<KeyRound aria-hidden />}
        title={t('tokens.empty.title')}
        description={t('tokens.empty.description')}
        action={createButton}
      />
    );
  } else {
    table = (
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>{t('tokens.columns.name')}</TableHead>
            <TableHead className="max-xl:hidden">{t('tokens.columns.token')}</TableHead>
            <TableHead className="whitespace-normal max-md:hidden">
              <span className="inline-flex flex-wrap items-center gap-1.5">
                {t('tokens.columns.created')}
                <BeApiTag field="created_at" wrap />
              </span>
            </TableHead>
            <TableHead className="max-xl:hidden">{t('tokens.columns.lastUsed')}</TableHead>
            <TableHead className="max-md:hidden">{t('tokens.columns.expires')}</TableHead>
            <TableHead className="max-md:hidden">{t('tokens.columns.status')}</TableHead>
            <TableHead>
              <span className="sr-only">{t('tokens.columns.actions')}</span>
            </TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {query.data.map((token) => {
            const status = statusOf(token);
            const expiry = expiresAt(token);
            return (
              <TableRow key={token.id}>
                <th scope="row" className="px-4 py-3 text-left font-semibold whitespace-nowrap">
                  {token.name}
                  <div className="font-mono text-small font-normal text-muted xl:hidden">
                    {token.token_prefix}…
                  </div>
                  <StatusLabel
                    tone={statusTone[status]}
                    className="text-small font-normal md:hidden"
                  >
                    {t(`tokens.status.${status}`)}
                  </StatusLabel>
                </th>
                <TableCell className="font-mono text-muted max-xl:hidden">
                  {token.token_prefix}…
                </TableCell>
                <TableCell className="whitespace-nowrap max-md:hidden">
                  {formatDate(mockTokenCreatedAt(token.id))}
                </TableCell>
                <TableCell className="whitespace-nowrap text-muted max-xl:hidden">
                  {token.last_used_at
                    ? formatRelativeTime(token.last_used_at)
                    : t('tokens.notUsed')}
                </TableCell>
                <TableCell className="whitespace-nowrap max-md:hidden">
                  {expiry ? formatDate(expiry) : t('tokens.never')}
                </TableCell>
                <TableCell className="max-md:hidden">
                  <StatusLabel tone={statusTone[status]} className="whitespace-normal">
                    {t(`tokens.status.${status}`)}
                  </StatusLabel>
                </TableCell>
                <TableCell className="pl-0 text-right">
                  {status === 'active' ? (
                    <Button size="sm" variant="text-danger" onClick={() => setRevoking(token)}>
                      {t('tokens.revoke')}
                    </Button>
                  ) : (
                    <span className="text-muted">—</span>
                  )}
                </TableCell>
              </TableRow>
            );
          })}
        </TableBody>
      </Table>
    );
  }

  return (
    <>
      <PageHeader
        title={t('tokens.title')}
        description={t('tokens.subtitle')}
        actions={createButton}
      />

      {created && (
        <section
          aria-label={t('tokens.createdTitle', { name: created.name })}
          className="flex flex-col gap-3 rounded-table border border-ok bg-surface p-4"
        >
          <p className="flex items-center gap-2 font-semibold">
            <ShieldCheck aria-hidden className="size-4 text-ok" />
            {t('tokens.createdTitle', { name: created.name })}
          </p>
          <p className="text-muted">{t('tokens.createdHint')}</p>
          <CodeBlock copy={created.raw_token} />
          <Button size="sm" className="w-fit" onClick={() => setCreated(null)}>
            {t('tokens.dismiss')}
          </Button>
        </section>
      )}

      {table}
      <McpGuide />

      <CreateTokenDialog open={createOpen} onOpenChange={setCreateOpen} onCreated={setCreated} />
      <ConfirmDeleteDialog
        open={revoking !== null}
        onOpenChange={(open) => !open && setRevoking(null)}
        title={t('tokens.revokeDialog.title', { name: revoking?.name ?? '' })}
        description={t('tokens.revokeDialog.description')}
        confirmLabel={t('tokens.revokeDialog.submit')}
        pending={revoke.isPending}
        onConfirm={() =>
          revoking &&
          revoke.mutate(revoking.id, {
            onSuccess: () => {
              notify.success(t('tokens.revokeDialog.done'), revoking.name);
              setRevoking(null);
            },
            onError: (error) => notify.error(error),
          })
        }
      />
    </>
  );
}
