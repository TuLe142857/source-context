import { QueryClient } from '@tanstack/react-query';
import { ApiError } from '@/api/types/common';

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      // Retry once on network/5xx errors only: a 4xx (incl. 401 after a failed
      // token refresh) will not change by asking again.
      retry: (failureCount, error) => {
        if (error instanceof ApiError && error.status !== null && error.status < 500) {
          return false;
        }
        return failureCount < 1;
      },
      refetchOnWindowFocus: false,
    },
  },
});
