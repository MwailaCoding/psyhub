"use client";

import React, {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useState,
} from "react";
import { ApiClientError } from "@/lib/api";
import { authService } from "@/services/auth.service";
import type { LoginRequest, UserMeResponse } from "@/types/auth";

export type SessionStatus =
  | "idle"
  | "loading"
  | "authenticated"
  | "unauthenticated"
  | "error";

export interface SessionContextValue {
  status: SessionStatus;
  user: UserMeResponse | null;
  error: ApiClientError | null;
  refreshSession: () => Promise<UserMeResponse | null>;
  login: (credentials: LoginRequest) => Promise<UserMeResponse | null>;
  logout: () => Promise<void>;
}

const SessionContext = createContext<SessionContextValue | null>(null);

/**
 * Cookie-based Session Context Provider.
 *
 * Strictly uses HttpOnly `psychhub_session` cookies via `credentials: "include"`.
 * Never reads or writes tokens in localStorage or sessionStorage.
 * Does not eagerly probe `/api/v1/auth/me` on mount unless triggered by
 * protected routes or explicit `refreshSession()`.
 */
export function SessionProvider({ children }: { children: React.ReactNode }) {
  const [status, setStatus] = useState<SessionStatus>("idle");
  const [user, setUser] = useState<UserMeResponse | null>(null);
  const [error, setError] = useState<ApiClientError | null>(null);

  const refreshSession = useCallback(async (): Promise<UserMeResponse | null> => {
    setStatus("loading");
    setError(null);
    try {
      const result = await authService.getMe();
      setUser(result.data);
      setStatus("authenticated");
      return result.data;
    } catch (err) {
      if (err instanceof ApiClientError && err.isAuthError) {
        setUser(null);
        setStatus("unauthenticated");
        return null;
      }
      const normalized =
        err instanceof ApiClientError
          ? err
          : new ApiClientError({
              status: 0,
              errorCode: "SESSION_CHECK_FAILED",
              message: "Unable to verify active session.",
              correlationId: "client",
            });
      setUser(null);
      setError(normalized);
      setStatus("error");
      return null;
    }
  }, []);

  const login = useCallback(
    async (credentials: LoginRequest): Promise<UserMeResponse | null> => {
      setStatus("loading");
      setError(null);
      try {
        await authService.login(credentials);
        return await refreshSession();
      } catch (err) {
        const normalized =
          err instanceof ApiClientError
            ? err
            : new ApiClientError({
                status: 0,
                errorCode: "LOGIN_FAILED",
                message: "Unable to complete login.",
                correlationId: "client",
              });
        setUser(null);
        setError(normalized);
        setStatus("unauthenticated");
        throw normalized;
      }
    },
    [refreshSession],
  );

  const logout = useCallback(async (): Promise<void> => {
    try {
      await authService.logout();
    } finally {
      setUser(null);
      setError(null);
      setStatus("unauthenticated");
    }
  }, []);

  const value = useMemo<SessionContextValue>(
    () => ({
      status,
      user,
      error,
      refreshSession,
      login,
      logout,
    }),
    [status, user, error, refreshSession, login, logout],
  );

  return (
    <SessionContext.Provider value={value}>{children}</SessionContext.Provider>
  );
}

export function useSessionContext(): SessionContextValue {
  const ctx = useContext(SessionContext);
  if (!ctx) {
    throw new Error("useSessionContext must be used inside <SessionProvider>.");
  }
  return ctx;
}
