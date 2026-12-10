import { createContext } from 'react';
import type { UserResponse } from '@/api/types/auth';

/** Provided by ProtectedRoute once /auth/me has answered; null outside the signed-in area. */
export const CurrentUserContext = createContext<UserResponse | null>(null);
