/**
 * Identity & Authentication Types (from /api/v1/auth/* live OpenAPI)
 */

export type AccountIntent = "client" | "professional";

export interface RegisterRequest {
  email: string;
  password: string;
  first_name: string;
  last_name: string;
  phone_number?: string | null;
  account_intent?: AccountIntent;
  date_of_birth: string; // YYYY-MM-DD
  timezone?: string;
  locale?: string;
}

export interface RegisterResponse {
  user_id: string;
  email: string;
  account_status: string;
  email_verified: boolean;
  message: string;
  verification_token_debug?: string | null;
}

export interface VerifyEmailRequest {
  token: string;
}

export interface VerifyEmailResponse {
  status: string;
  email_verified: boolean;
  message: string;
}

export interface LoginRequest {
  email: string;
  password: string;
}

export interface LoginResponse {
  user_id: string;
  email: string;
  roles: string[];
  account_status: string;
  session_token?: string | null;
  first_name?: string | null;
  last_name?: string | null;
}

export interface ForgotPasswordRequest {
  email: string;
}

export interface ResetPasswordRequest {
  token: string;
  new_password: string;
}

export interface MessageResponse {
  message: string;
}

export interface RevokeAllSessionsResponse {
  message: string;
  revoked_count: number;
}

export interface UserMeResponse {
  user_id: string;
  email: string;
  account_status: string;
  roles: string[];
  permissions: string[];
  email_verified: boolean;
  phone_verified: boolean;
  first_name?: string | null;
  last_name?: string | null;
  timezone?: string | null;
  locale?: string | null;
}
