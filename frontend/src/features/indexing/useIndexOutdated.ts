import { useTranslation } from 'react-i18next';
import { notify } from '@/lib/notify';
import { useTriggerWorkspaceIndexMutation } from './useIndexing';

/**
 * "Index outdated" for a workspace: starts jobs for repositories that are not indexed at their
 * head, then summarises, e.g. "Started 2, skipped 3" (requirements §8.2).
 */
export function useIndexOutdated(workspaceId: number) {
  const { t } = useTranslation('workspace');
  const trigger = useTriggerWorkspaceIndexMutation(workspaceId);
  const run = () =>
    trigger.mutate(
      { only_outdated: true },
      {
        onSuccess: ({ created = [], skipped = [] }) => {
          if (created.length === 0) {
            notify.info(t('header.indexNothing'));
          } else {
            notify.success(
              t('header.indexStarted', { started: created.length, skipped: skipped.length })
            );
          }
        },
        onError: (error) => notify.error(error),
      }
    );
  return { run, pending: trigger.isPending };
}
