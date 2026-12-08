import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  changePasswordApi,
  forgotPasswordApi,
  getMeApi,
  loginApi,
  logoutApi,
  registerApi,
  registerVerifyOtpApi,
  resendRegisterOtpApi,
  resetPasswordApi,
} from '@/api/auth.api';
import type {
  ChangePasswordRequest,
  ForgotPasswordRequest,
  RegisterRequest,
  RegisterVerifyRequest,
  ResetPasswordRequest,
  TokenResponse,
  UserLoginRequest,
} from '@/api/types/auth';
import { logout as logoutAction, setUser } from '@/store/authSlice';
import { useAppDispatch, useAppSelector } from '@/store/hooks';

export const ME_QUERY_KEY = ['auth', 'me'] as const;

export function useSession() {
  return useAppSelector((state) => state.auth);
}

/**
 * Loads the current user from the auth cookies. A missing/expired access
 * cookie is refreshed transparently by the http client; if that fails too
 * the query errors with a 401 and the session-expired handler logs out.
 */
export function useCurrentUserQuery() {
  const dispatch = useAppDispatch();

  return useQuery({
    queryKey: ME_QUERY_KEY,
    queryFn: async () => {
      const user = await getMeApi();
      dispatch(setUser(user));
      return user;
    },
    retry: false,
    staleTime: 5 * 60 * 1000,
  });
}

/** Stores the user returned with freshly issued tokens (the tokens themselves are cookies). */
function useOnAuthenticated() {
  const dispatch = useAppDispatch();
  const queryClient = useQueryClient();
  return (res: TokenResponse) => {
    dispatch(setUser(res.user));
    queryClient.setQueryData(ME_QUERY_KEY, res.user);
  };
}

export function useLoginMutation() {
  const onAuthenticated = useOnAuthenticated();
  return useMutation({
    mutationFn: (data: UserLoginRequest) => loginApi(data),
    onSuccess: onAuthenticated,
  });
}

/** Step 1: request an OTP for the given email. */
export function useRegisterRequestOtpMutation() {
  return useMutation({
    mutationFn: (data: RegisterRequest) => registerApi(data),
  });
}

/** Sends a new registration OTP; the previous code stops working. */
export function useResendRegisterOtpMutation() {
  return useMutation({
    mutationFn: (data: RegisterRequest) => resendRegisterOtpApi(data),
  });
}

/** Step 2: verify the OTP and complete registration. */
export function useRegisterVerifyOtpMutation() {
  const onAuthenticated = useOnAuthenticated();
  return useMutation({
    mutationFn: (data: RegisterVerifyRequest) => registerVerifyOtpApi(data),
    onSuccess: onAuthenticated,
  });
}

export function useForgotPasswordMutation() {
  return useMutation({
    mutationFn: (data: ForgotPasswordRequest) => forgotPasswordApi(data),
  });
}

export function useResetPasswordMutation() {
  return useMutation({
    mutationFn: (data: ResetPasswordRequest) => resetPasswordApi(data),
  });
}

export function useChangePasswordMutation() {
  return useMutation({
    mutationFn: (data: ChangePasswordRequest) => changePasswordApi(data),
  });
}

/** Revokes the session server-side (clears the cookies), then local state. */
export function useLogout() {
  const dispatch = useAppDispatch();
  const queryClient = useQueryClient();
  return async () => {
    await logoutApi();
    dispatch(logoutAction());
    queryClient.clear();
  };
}
