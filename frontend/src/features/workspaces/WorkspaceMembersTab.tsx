import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { Plus, UserMinus } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import type { MemberResponse } from '@/api/types/workspace';
import { FormField } from '@/components/patterns/FormField';
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog';
import { Button } from '@/components/ui/button';
import { IconButton } from '@/components/ui/icon-button';
import { Input } from '@/components/ui/input';
import { Pill } from '@/components/ui/pill';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table';
import { useCurrentUser } from '@/features/auth/useCurrentUser';
import { isClientError } from '@/lib/apiError';
import { initials } from '@/lib/initials';
import { notify } from '@/lib/notify';
import { useErrorMessage } from '@/lib/useErrorMessage';
import { TabQueryState } from './TabQueryState';
import { addMemberSchema, type AddMemberValues } from './schemas';
import {
  useAddMemberMutation,
  useRemoveMemberMutation,
  useWorkspaceMembersQuery,
} from './useWorkspaces';
import { useWorkspaceOutlet } from './workspaceRoute';

function displayName(member: MemberResponse): string {
  return member.full_name || member.username || member.email || `#${member.user_id}`;
}

function AddMemberForm({ workspaceId }: { workspaceId: number }) {
  const { t } = useTranslation('workspace');
  const errorMessage = useErrorMessage();
  const add = useAddMemberMutation(workspaceId);
  const form = useForm<AddMemberValues>({
    resolver: zodResolver(addMemberSchema),
    defaultValues: { email: '' },
  });
  const onSubmit = form.handleSubmit(({ email }) =>
    add.mutate(
      { email },
      {
        onSuccess: () => {
          notify.success(t('members.added'), email);
          form.reset();
        },
        onError: (error) => {
          if (!isClientError(error)) notify.error(error);
        },
      }
    )
  );
  const fieldError = isClientError(add.error) ? errorMessage(add.error) : undefined;

  return (
    <section aria-labelledby="mb-add" className="flex flex-col gap-3">
      <h2 id="mb-add" className="text-h2">
        {t('members.add')}
      </h2>
      <form noValidate onSubmit={onSubmit} className="flex flex-wrap items-start gap-2">
        <FormField
          className="max-w-110 flex-[1_1_260px]"
          label={t('members.email')}
          hint={t('members.hint')}
          error={form.formState.errors.email?.message ?? fieldError}
        >
          {(control) => (
            <div className="flex gap-2">
              <Input
                {...control}
                type="email"
                autoComplete="off"
                placeholder={t('members.emailPlaceholder')}
                {...form.register('email')}
              />
              <Button type="submit" variant="primary" disabled={add.isPending}>
                <Plus aria-hidden />
                {t('members.submit')}
              </Button>
            </div>
          )}
        </FormField>
      </form>
    </section>
  );
}

/** `/workspaces/:id/members` (canvas: WorkspaceMembers). */
export function WorkspaceMembersTab() {
  const { t } = useTranslation('workspace');
  const { t: tc } = useTranslation();
  const { workspace } = useWorkspaceOutlet();
  const user = useCurrentUser();
  const navigate = useNavigate();
  const query = useWorkspaceMembersQuery(workspace.id);
  const remove = useRemoveMemberMutation(workspace.id);
  const [removing, setRemoving] = useState<MemberResponse | null>(null);
  const isOwner = workspace.owner_id === user.id;
  const leaving = removing?.user_id === user.id;

  const confirmRemove = () => {
    if (!removing) return;
    remove.mutate(removing.user_id, {
      onSuccess: () => {
        setRemoving(null);
        if (leaving) {
          void navigate('/workspaces', { replace: true });
        } else {
          notify.success(t('members.removed'), displayName(removing));
        }
      },
      onError: (error) => notify.error(error),
    });
  };

  return (
    <>
      <AddMemberForm workspaceId={workspace.id} />
      <TabQueryState query={query}>
        {(members) => (
          <section aria-labelledby="mb-list" className="flex flex-col gap-3">
            <h2 id="mb-list" className="text-h2">
              {t('members.count', { count: members.length })}
            </h2>
            <Table>
              <TableHeader className="max-md:hidden">
                <TableRow>
                  <TableHead>{t('members.columns.member')}</TableHead>
                  <TableHead>{t('members.columns.email')}</TableHead>
                  <TableHead>{t('members.columns.role')}</TableHead>
                  <TableHead className="w-12">
                    <span className="sr-only">{t('members.columns.actions')}</span>
                  </TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {members.map((member) => {
                  const memberIsOwner = member.user_id === workspace.owner_id;
                  const isMe = member.user_id === user.id;
                  const canRemove = !memberIsOwner && (isOwner || isMe);
                  return (
                    <TableRow key={member.user_id}>
                      <th scope="row" className="px-4 py-3 text-left font-normal">
                        <div className="flex min-w-0 items-center gap-3">
                          <span
                            aria-hidden
                            className="inline-flex size-8 flex-none items-center justify-center rounded-full bg-subtle text-small font-semibold"
                          >
                            {initials(member.full_name, member.username ?? member.email ?? '?')}
                          </span>
                          <div className="min-w-0">
                            <div className="truncate font-medium">
                              {displayName(member)}
                              {isMe && <span className="text-muted"> · {t('members.you')}</span>}
                            </div>
                            {member.username && (
                              <div className="truncate text-small text-muted">
                                @{member.username}
                              </div>
                            )}
                            <div className="truncate text-small text-muted md:hidden">
                              {member.email}
                            </div>
                          </div>
                        </div>
                      </th>
                      <TableCell className="text-muted max-md:hidden">{member.email}</TableCell>
                      <TableCell className="max-md:hidden">
                        <Pill>{memberIsOwner ? t('members.owner') : t('members.member')}</Pill>
                      </TableCell>
                      <TableCell className="text-right">
                        {canRemove && (
                          <IconButton
                            aria-label={t('members.remove')}
                            onClick={() => setRemoving(member)}
                          >
                            <UserMinus />
                          </IconButton>
                        )}
                      </TableCell>
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>
          </section>
        )}
      </TabQueryState>

      <AlertDialog open={removing !== null} onOpenChange={(open) => !open && setRemoving(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>
              {leaving
                ? t('members.leaveTitle', { workspace: workspace.workspace_name })
                : t('members.removeTitle', { name: removing ? displayName(removing) : '' })}
            </AlertDialogTitle>
            <AlertDialogDescription>
              {leaving
                ? t('members.leaveDescription')
                : t('members.removeDescription', {
                    email: removing?.email ?? '',
                    workspace: workspace.workspace_name,
                  })}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>{tc('actions.cancel')}</AlertDialogCancel>
            <Button variant="danger" disabled={remove.isPending} onClick={confirmRemove}>
              {leaving ? t('members.leaveSubmit') : t('members.removeSubmit')}
            </Button>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </>
  );
}
