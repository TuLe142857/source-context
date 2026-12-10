import { useState, type FormEvent } from 'react';
import { toast } from 'sonner';
import { Loader2 } from 'lucide-react';
import { Button } from '@/components/ui/button';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import { ProjectFields } from './ProjectFields';
import { useCreateProjectMutation } from '@/hooks/useProjects';
import type { SourceLanguage } from '@/api/types/project';
import { formatProjectPath } from '@/lib/format';
import { getErrorMessage } from '@/lib/errors';

interface AddProjectDialogProps {
  workspaceId: number;
  repositoryId: number;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

export function AddProjectDialog({ workspaceId, repositoryId, open, onOpenChange }: AddProjectDialogProps) {
  const createMutation = useCreateProjectMutation(workspaceId);
  const [path, setPath] = useState('');
  const [language, setLanguage] = useState<SourceLanguage>('python');

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    createMutation.mutate(
      { repositoryId, data: { path, language } },
      {
        onSuccess: (project) => {
          toast.success(`Đã thêm sub-project "${formatProjectPath(project.path)}".`);
          onOpenChange(false);
          setPath('');
          setLanguage('python');
        },
        onError: (err) => toast.error(getErrorMessage(err)),
      }
    );
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <form onSubmit={handleSubmit}>
          <DialogHeader>
            <DialogTitle>Thêm sub-project</DialogTitle>
            <DialogDescription>
              Chỉ định thư mục và ngôn ngữ chính để pipeline lập chỉ mục xử lý. Sub-project mới cần được
              index lại.
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-4 py-4">
            <ProjectFields
              idPrefix={`add-project-${repositoryId}`}
              path={path}
              language={language}
              onPathChange={setPath}
              onLanguageChange={setLanguage}
            />
          </div>
          <DialogFooter>
            <Button variant="primary" type="submit" disabled={createMutation.isPending}>
              {createMutation.isPending ? <Loader2 className="w-4 h-4 animate-spin" /> : 'Thêm sub-project'}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
