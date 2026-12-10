import { useState, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { toast } from 'sonner';
import { ArrowLeft, ArrowRight, Loader2 } from 'lucide-react';
import { AuthLayout } from '@/app/layouts/AuthLayout';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { useForgotPasswordMutation, useResetPasswordMutation } from '@/hooks/useAuth';
import { getErrorMessage } from '@/lib/errors';

export function ForgotPasswordPage() {
  const navigate = useNavigate();
  const forgotMutation = useForgotPasswordMutation();
  const resetMutation = useResetPasswordMutation();

  const [step, setStep] = useState<'request' | 'reset'>('request');
  const [usernameOrEmail, setUsernameOrEmail] = useState('');
  const [maskedEmail, setMaskedEmail] = useState('');
  const [otp, setOtp] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [mismatch, setMismatch] = useState(false);

  const requestCode = (onSuccess?: () => void) => {
    forgotMutation.mutate(
      { username_or_email: usernameOrEmail },
      {
        onSuccess: (res) => {
          setMaskedEmail(res.masked_email);
          onSuccess?.();
        },
      }
    );
  };

  const handleRequest = (e: FormEvent) => {
    e.preventDefault();
    requestCode(() => setStep('reset'));
  };

  const handleResend = () => {
    requestCode(() => toast.success('Đã gửi lại mã đặt lại mật khẩu.'));
  };

  const handleReset = (e: FormEvent) => {
    e.preventDefault();
    if (newPassword !== confirmPassword) {
      setMismatch(true);
      return;
    }
    setMismatch(false);
    resetMutation.mutate(
      { username_or_email: usernameOrEmail, otp, new_password: newPassword },
      {
        onSuccess: () => {
          toast.success('Đặt lại mật khẩu thành công. Vui lòng đăng nhập bằng mật khẩu mới.');
          navigate('/login', { replace: true });
        },
      }
    );
  };

  if (step === 'request') {
    return (
      <AuthLayout
        title="Quên mật khẩu"
        subtitle="Hệ thống quản lý workspace & mã nguồn thông minh"
        footer="Powered by SourceContext"
      >
        <form onSubmit={handleRequest} className="space-y-4">
          <p className="text-xs text-muted-foreground -mt-2">
            Nhập username hoặc email, chúng tôi sẽ gửi mã đặt lại mật khẩu tới email của tài khoản.
          </p>

          {forgotMutation.isError && (
            <p className="text-xs text-destructive bg-destructive/10 border border-destructive/30 rounded-xl p-3">
              {getErrorMessage(forgotMutation.error)}
            </p>
          )}

          <div className="space-y-1.5">
            <Label htmlFor="username_or_email">Username hoặc Email</Label>
            <Input
              id="username_or_email"
              required
              value={usernameOrEmail}
              onChange={(e) => setUsernameOrEmail(e.target.value)}
              placeholder="username hoặc you@example.com"
            />
          </div>

          <Button variant="primary" type="submit" className="w-full" disabled={forgotMutation.isPending}>
            {forgotMutation.isPending ? (
              <Loader2 className="w-4 h-4 animate-spin" />
            ) : (
              <>
                Gửi mã <ArrowRight className="w-4 h-4" />
              </>
            )}
          </Button>
        </form>

        <p className="text-center text-xs text-muted-foreground mt-6">
          Nhớ mật khẩu rồi?{' '}
          <Link to="/login" className="text-primary font-medium hover:underline">
            Đăng nhập
          </Link>
        </p>
      </AuthLayout>
    );
  }

  return (
    <AuthLayout
      title="Đặt lại mật khẩu"
      subtitle="Hệ thống quản lý workspace & mã nguồn thông minh"
      footer="Powered by SourceContext"
    >
      <form onSubmit={handleReset} className="space-y-4">
        <p className="text-xs text-muted-foreground -mt-2">
          Nếu tài khoản tồn tại, mã đã được gửi tới{' '}
          <span className="font-medium text-foreground">{maskedEmail}</span>.
        </p>

        {(resetMutation.isError || mismatch) && (
          <p className="text-xs text-destructive bg-destructive/10 border border-destructive/30 rounded-xl p-3">
            {mismatch ? 'Mật khẩu xác nhận không khớp.' : getErrorMessage(resetMutation.error)}
          </p>
        )}

        <div className="space-y-1.5">
          <Label htmlFor="otp">Mã xác thực *</Label>
          <Input
            id="otp"
            required
            inputMode="numeric"
            autoComplete="one-time-code"
            value={otp}
            onChange={(e) => setOtp(e.target.value)}
            placeholder="Nhập mã 6 số"
          />
        </div>

        <div className="space-y-1.5">
          <Label htmlFor="new_password">Mật khẩu mới *</Label>
          <Input
            id="new_password"
            type="password"
            required
            autoComplete="new-password"
            value={newPassword}
            onChange={(e) => setNewPassword(e.target.value)}
            placeholder="••••••••"
          />
        </div>

        <div className="space-y-1.5">
          <Label htmlFor="confirm_password">Xác nhận mật khẩu mới *</Label>
          <Input
            id="confirm_password"
            type="password"
            required
            autoComplete="new-password"
            value={confirmPassword}
            onChange={(e) => setConfirmPassword(e.target.value)}
            placeholder="••••••••"
          />
        </div>

        <Button variant="primary" type="submit" className="w-full" disabled={resetMutation.isPending}>
          {resetMutation.isPending ? (
            <Loader2 className="w-4 h-4 animate-spin" />
          ) : (
            <>
              Đặt lại mật khẩu <ArrowRight className="w-4 h-4" />
            </>
          )}
        </Button>

        <div className="flex items-center justify-between text-xs">
          <button
            type="button"
            onClick={() => setStep('request')}
            className="flex items-center gap-1 text-muted-foreground hover:text-primary"
          >
            <ArrowLeft className="w-3.5 h-3.5" /> Đổi tài khoản
          </button>
          <button
            type="button"
            onClick={handleResend}
            disabled={forgotMutation.isPending}
            className="text-primary font-medium hover:underline disabled:opacity-50"
          >
            {forgotMutation.isPending ? 'Đang gửi...' : 'Gửi lại mã'}
          </button>
        </div>

        {forgotMutation.isError && (
          <p className="text-xs text-destructive">{getErrorMessage(forgotMutation.error)}</p>
        )}
      </form>
    </AuthLayout>
  );
}
