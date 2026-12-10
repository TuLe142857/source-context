import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { toast } from 'sonner';
import { Trash2 } from 'lucide-react';
import { Button } from '@/components/ui/button';
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog';
import { useCurrentUser } from '@/features/auth/useCurrentUser';
import { useDeleteWorkspaceMutation } from '@/hooks/useWorkspaces';
import type { WorkspaceResponse } from '@/api/types/workspace';
import { getErrorMessage } from '@/lib/errors';

export function OverviewPanel({ workspace }: { workspace: WorkspaceResponse }) {
  const user = useCurrentUser();
  const navigate = useNavigate();
  const deleteMutation = useDeleteWorkspaceMutation();

  const [deleteOpen, setDeleteOpen] = useState(false);

  const isOwner = user?.id === workspace.owner_id;

  const handleDelete = () => {
    deleteMutation.mutate(workspace.id, {
      onSuccess: () => {
        toast.success(`Đã xoá workspace "${workspace.workspace_name}".`);
        navigate('/workspaces', { replace: true });
      },
      onError: (err) => toast.error(getErrorMessage(err)),
    });
  };

  return (
    <div className="space-y-6 max-w-lg">
      <div className="space-y-4">
        <h3 className="font-semibold text-foreground">Thông tin workspace</h3>
        <div className="space-y-1.5">
          <p className="text-xs text-muted-foreground">Tên workspace</p>
          <p className="text-sm text-foreground">{workspace.workspace_name}</p>
        </div>
        <div className="space-y-1.5">
          <p className="text-xs text-muted-foreground">Mô tả</p>
          <p className="text-sm text-foreground">{workspace.description || '—'}</p>
        </div>
      </div>

      {isOwner && (
        <div className="rounded-2xl border border-destructive/30 bg-destructive/5 p-4 space-y-3">
          <div>
            <h4 className="text-sm font-semibold text-destructive">Vùng nguy hiểm</h4>
            <p className="text-xs text-muted-foreground mt-1">
              Xoá workspace sẽ xoá toàn bộ repository, sub-project, lịch sử index và thành viên bên trong.
            </p>
          </div>
          <Button variant="danger" size="sm" onClick={() => setDeleteOpen(true)}>
            <Trash2 className="w-3.5 h-3.5" /> Xoá workspace
          </Button>
        </div>
      )}

      <AlertDialog open={deleteOpen} onOpenChange={setDeleteOpen}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Xoá workspace "{workspace.workspace_name}"?</AlertDialogTitle>
            <AlertDialogDescription>Hành động này không thể hoàn tác.</AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Huỷ</AlertDialogCancel>
            <AlertDialogAction onClick={handleDelete} disabled={deleteMutation.isPending}>
              Xoá vĩnh viễn
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}
