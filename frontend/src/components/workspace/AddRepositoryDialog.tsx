import { useState, type FormEvent } from 'react';
import { toast } from 'sonner';
import { ArrowLeft, Loader2 } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { useCreateRepositoryMutation, useGitHubBranchesMutation } from '@/hooks/useRepositories';
import type { RemoteBranchesResponse } from '@/api/types/repository';
import { getErrorMessage } from '@/lib/errors';

interface AddRepositoryDialogProps {
  workspaceId: number;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

/** Step 1: GitHub URL → remote branches. Step 2: pick the ONE branch to track. */
export function AddRepositoryDialog({ workspaceId, open, onOpenChange }: AddRepositoryDialogProps) {
  const branchesMutation = useGitHubBranchesMutation();
  const createMutation = useCreateRepositoryMutation(workspaceId);

  const [gitUrl, setGitUrl] = useState('');
  const [remote, setRemote] = useState<RemoteBranchesResponse | null>(null);
  const [branchName, setBranchName] = useState('');

  const reset = () => {
    setGitUrl('');
    setRemote(null);
    setBranchName('');
  };

  const handleOpenChange = (next: boolean) => {
    if (!next) reset();
    onOpenChange(next);
  };

  const handleInspect = (e: FormEvent) => {
    e.preventDefault();
    branchesMutation.mutate(gitUrl, {
      onSuccess: (res) => {
        setRemote(res);
        setBranchName(res.default_branch ?? res.branches[0] ?? '');
      },
      onError: (err) => toast.error(getErrorMessage(err)),
    });
  };

  const handleCreate = (e: FormEvent) => {
    e.preventDefault();
    if (!remote || !branchName) {
      toast.error('Chọn một branch để theo dõi.');
      return;
    }
    createMutation.mutate(
      { git_url: remote.git_url, branch_name: branchName, auto_index: false, index_now: false },
      {
        onSuccess: (repo) => {
          toast.success(`Đã thêm ${repo.name} @ ${repo.branch_name}.`);
          handleOpenChange(false);
        },
        onError: (err) => toast.error(getErrorMessage(err)),
      }
    );
  };

  return (
    <Dialog open={open} onOpenChange={handleOpenChange}>
      <DialogContent>
        {!remote ? (
          <form onSubmit={handleInspect}>
            <DialogHeader>
              <DialogTitle>Thêm repository — Bước 1/2</DialogTitle>
              <DialogDescription>Nhập URL GitHub để xem các branch khả dụng.</DialogDescription>
            </DialogHeader>
            <div className="space-y-4 py-4">
              <div className="space-y-1.5">
                <Label htmlFor="repo-git-url">GitHub URL</Label>
                <Input
                  id="repo-git-url"
                  required
                  value={gitUrl}
                  onChange={(e) => setGitUrl(e.target.value)}
                  placeholder="https://github.com/owner/repo"
                />
              </div>
            </div>
            <DialogFooter>
              <Button variant="primary" type="submit" disabled={branchesMutation.isPending}>
                {branchesMutation.isPending ? <Loader2 className="w-4 h-4 animate-spin" /> : 'Xem branches'}
              </Button>
            </DialogFooter>
          </form>
        ) : (
          <form onSubmit={handleCreate}>
            <DialogHeader>
              <DialogTitle>Thêm repository — Bước 2/2</DialogTitle>
              <DialogDescription>
                Chọn branch cần theo dõi cho "{remote.owner}/{remote.repo_name}". Sau khi thêm, cấu hình
                sub-project và tự động index ngay trên repository.
              </DialogDescription>
            </DialogHeader>
            <div className="space-y-4 py-4">
              <div className="space-y-1.5">
                <Label>Branch</Label>
                <Select value={branchName} onValueChange={setBranchName}>
                  <SelectTrigger className="w-full font-mono">
                    <SelectValue placeholder="Chọn branch" />
                  </SelectTrigger>
                  <SelectContent>
                    {remote.branches.map((branch) => (
                      <SelectItem key={branch} value={branch} className="font-mono">
                        {branch}
                        {branch === remote.default_branch ? ' (mặc định)' : ''}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
            </div>
            <DialogFooter className="sm:justify-between">
              <Button type="button" variant="ghost" onClick={() => setRemote(null)}>
                <ArrowLeft className="w-4 h-4" /> Quay lại
              </Button>
              <Button variant="primary" type="submit" disabled={createMutation.isPending || !branchName}>
                {createMutation.isPending ? <Loader2 className="w-4 h-4 animate-spin" /> : 'Thêm repository'}
              </Button>
            </DialogFooter>
          </form>
        )}
      </DialogContent>
    </Dialog>
  );
}
