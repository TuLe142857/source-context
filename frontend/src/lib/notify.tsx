import { toast } from 'sonner';
import { getErrorMessage } from '@/lib/errors';

/**
 * Toasts (DESIGN.md §6, requirements §8.2). Success and info hide after 4s and are announced
 * politely; errors stay until closed and are announced as alerts. Form errors belong under the
 * field, not in a toast.
 */
export const notify = {
  success(title: string, description?: string) {
    toast.success(<span role="status">{title}</span>, { description });
  },
  info(title: string, description?: string) {
    toast.info(<span role="status">{title}</span>, { description });
  },
  /** Pass a message, or any thrown value to show its translated error code. */
  error(titleOrError: unknown, description?: string) {
    const title = typeof titleOrError === 'string' ? titleOrError : getErrorMessage(titleOrError);
    toast.error(<span role="alert">{title}</span>, {
      description,
      duration: Infinity,
      closeButton: true,
    });
  },
};
