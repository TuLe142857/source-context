import { useState, type FormEvent } from 'react';
import { toast } from 'sonner';
import { Loader2, LockKeyhole } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { useChangePasswordMutation } from '@/hooks/useAuth';
import { getErrorMessage } from '@/lib/errors';

export function ChangePasswordPage() {
  const changeMutation = useChangePasswordMutation();
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [mismatch, setMismatch] = useState(false);

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (newPassword !== confirmPassword) {
      setMismatch(true);
      return;
    }
    setMismatch(false);
    changeMutation.mutate(
      { current_password: currentPassword, new_password: newPassword },
      {
        onSuccess: () => {
          toast.success('Đổi mật khẩu thành công.');
          setCurrentPassword('');
          setNewPassword('');
          setConfirmPassword('');
        },
      }
    );
  };

  return (
    <div className="max-w-md space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-foreground flex items-center gap-2">
          <LockKeyhole className="w-6 h-6 text-primary" /> Đổi mật khẩu
        </h1>
        <p className="text-sm text-muted-foreground mt-1">
          Các phiên đăng nhập hiện tại vẫn được giữ nguyên sau khi đổi mật khẩu.
        </p>
      </div>

      <form onSubmit={handleSubmit} className="glass-panel rounded-2xl p-6 border border-white/10 space-y-4">
        {(changeMutation.isError || mismatch) && (
          <p className="text-xs text-destructive bg-destructive/10 border border-destructive/30 rounded-xl p-3">
            {mismatch ? 'Mật khẩu xác nhận không khớp.' : getErrorMessage(changeMutation.error)}
          </p>
        )}

        <div className="space-y-1.5">
          <Label htmlFor="current_password">Mật khẩu hiện tại</Label>
          <Input
            id="current_password"
            type="password"
            required
            autoComplete="current-password"
            value={currentPassword}
            onChange={(e) => setCurrentPassword(e.target.value)}
          />
        </div>

        <div className="space-y-1.5">
          <Label htmlFor="new_password">Mật khẩu mới</Label>
          <Input
            id="new_password"
            type="password"
            required
            autoComplete="new-password"
            value={newPassword}
            onChange={(e) => setNewPassword(e.target.value)}
          />
        </div>

        <div className="space-y-1.5">
          <Label htmlFor="confirm_password">Xác nhận mật khẩu mới</Label>
          <Input
            id="confirm_password"
            type="password"
            required
            autoComplete="new-password"
            value={confirmPassword}
            onChange={(e) => setConfirmPassword(e.target.value)}
          />
        </div>

        <Button variant="primary" type="submit" className="w-full" disabled={changeMutation.isPending}>
          {changeMutation.isPending ? <Loader2 className="w-4 h-4 animate-spin" /> : 'Đổi mật khẩu'}
        </Button>
      </form>
    </div>
  );
}
