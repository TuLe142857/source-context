import { createSlice, type PayloadAction } from '@reduxjs/toolkit';
import type { UserResponse } from '@/api/types/auth';

/**
 * Only the signed-in user's profile lives here. The tokens are HttpOnly
 * cookies managed by the backend: nothing is kept in localStorage, and
 * whether a session exists is learned by calling /auth/me.
 */
export interface AuthState {
  user: UserResponse | null;
}

const initialState: AuthState = {
  user: null,
};

const authSlice = createSlice({
  name: 'auth',
  initialState,
  reducers: {
    setUser(state, action: PayloadAction<UserResponse>) {
      state.user = action.payload;
    },
    logout(state) {
      state.user = null;
    },
  },
});

export const { setUser, logout } = authSlice.actions;
export default authSlice.reducer;
