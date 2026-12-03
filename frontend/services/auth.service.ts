import { PsychHubApiClient, apiClient } from "@/lib/api";
import type { ApiResult } from "@/types/api";
import type {
  ForgotPasswordRequest,
  LoginRequest,
  LoginResponse,
  MessageResponse,
  RegisterRequest,
  RegisterResponse,
  ResetPasswordRequest,
  RevokeAllSessionsResponse,
  UserMeResponse,
  VerifyEmailRequest,
  VerifyEmailResponse,
} from "@/types/auth";

/**
 * Cookie-based Authentication Service (/api/v1/auth/*)
 *
 * SECURITY RULE:
 * - Relies strictly on HttpOnly session cookies (`psychhub_session`) via
 *   `credentials: "include"` inside PsychHubApiClient.
 * - Never writes `session_token` or credentials to localStorage/sessionStorage.
 * - Does NOT call /api/v1/auth/refresh (confirmed absent in PH-IMPL-003).
 */
export class AuthService {
  constructor(private readonly client: PsychHubApiClient = apiClient) {}

  register(payload: RegisterRequest): Promise<ApiResult<RegisterResponse>> {
    return this.client.post<RegisterResponse, RegisterRequest>(
      "/api/v1/auth/register",
      payload,
    );
  }

  verifyEmail(
    payload: VerifyEmailRequest,
  ): Promise<ApiResult<VerifyEmailResponse>> {
    return this.client.post<VerifyEmailResponse, VerifyEmailRequest>(
      "/api/v1/auth/verify-email",
      payload,
    );
  }

  login(payload: LoginRequest): Promise<ApiResult<LoginResponse>> {
    return this.client.post<LoginResponse, LoginRequest>(
      "/api/v1/auth/login",
      payload,
    );
  }

  logout(): Promise<ApiResult<MessageResponse>> {
    return this.client.post<MessageResponse>("/api/v1/auth/logout");
  }

  revokeAllSessions(): Promise<ApiResult<RevokeAllSessionsResponse>> {
    return this.client.post<RevokeAllSessionsResponse>(
      "/api/v1/auth/sessions/revoke-all",
    );
  }

  forgotPassword(
    payload: ForgotPasswordRequest,
  ): Promise<ApiResult<MessageResponse>> {
    return this.client.post<MessageResponse, ForgotPasswordRequest>(
      "/api/v1/auth/forgot-password",
      payload,
    );
  }

  resetPassword(
    payload: ResetPasswordRequest,
  ): Promise<ApiResult<MessageResponse>> {
    return this.client.post<MessageResponse, ResetPasswordRequest>(
      "/api/v1/auth/reset-password",
      payload,
    );
  }

  getMe(): Promise<ApiResult<UserMeResponse>> {
    return this.client.get<UserMeResponse>("/api/v1/auth/me");
  }
}

export const authService = new AuthService();
