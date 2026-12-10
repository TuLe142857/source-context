import { useContext } from 'react';
import type { UserResponse } from '@/api/types/auth';
import { CurrentUserContext } from './CurrentUserContext';

/**
 * The signed-in user, inside routes guarded by ProtectedRoute. It reads what
 * `useCurrentUserQuery` loaded (React Query is the only source; there is no Redux copy), so it
 * never returns undefined and never fetches on its own.
 */
export function useCurrentUser(): UserResponse {
  const user = useContext(CurrentUserContext);
  if (!user) {
    throw new Error('useCurrentUser must be used inside a route guarded by ProtectedRoute');
  }
  return user;
}
