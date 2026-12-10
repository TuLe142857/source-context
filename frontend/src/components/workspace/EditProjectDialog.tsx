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
import { useUpdateProjectMutation } from '@/hooks/useProjects';
import type { ProjectResponse, SourceLanguage } from '@/api/types/project';
import { getErrorMessage } from '@/lib/errors';

interface EditProjectDialogProps {
  workspaceId: number;
  project: ProjectResponse;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

export function EditProjectDialog({ workspaceId, project, open, onOpenChange }: EditProjectDialogProps) {
  const updateMutation = useUpdateProjectMutation(workspaceId);
  const [path, setPath] = useState(project.path);
  const [language, setLanguage] = useState<SourceLanguage>(project.language);

  const handleOpenChange = (next: boolean) => {
    if (next) {
      setPath(project.path);
      setLanguage(project.language);
    }
    onOpenChange(next);
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    updateMutation.mutate(
      { projectId: project.id, data: { path, language } },
      {
        onSuccess: () => {
          toast.success('Đã cập nhật sub-project.');
          onOpenChange(false);
        },
        onError: (err) => toast.error(getErrorMessage(err)),
      }
    );
  };

  return (
    <Dialog open={open} onOpenChange={handleOpenChange}>
      <DialogContent>
        <form onSubmit={handleSubmit}>
          <DialogHeader>
            <DialogTitle>Sửa sub-project</DialogTitle>
            <DialogDescription>
              Đổi đường dẫn hoặc ngôn ngữ sẽ đưa sub-project về trạng thái chưa index.
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-4 py-4">
            <ProjectFields
              idPrefix={`edit-project-${project.id}`}
              path={path}
              language={language}
              onPathChange={setPath}
              onLanguageChange={setLanguage}
            />
          </div>
          <DialogFooter>
            <Button variant="primary" type="submit" disabled={updateMutation.isPending}>
              {updateMutation.isPending ? <Loader2 className="w-4 h-4 animate-spin" /> : 'Lưu thay đổi'}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
