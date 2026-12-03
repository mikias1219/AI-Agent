"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import {
  getAuth,
  login as apiLogin,
  loginWithTelegram as apiLoginTelegram,
  logout as apiLogout,
  register as apiRegister,
} from "@/lib/api/auth";
import { ApiError } from "@/lib/api/client";
import type { AuthStatus } from "@/lib/api/types";

export type UseAuthValue = {
  status: AuthStatus | null;
  loading: boolean;
  error: string | null;
  refresh: () => Promise<void>;
  login: (email: string | null, password: string, remember?: boolean) => Promise<void>;
  loginWithTelegram: (initData: string) => Promise<void>;
  register: (name: string, email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
};

const AuthContext = createContext<UseAuthValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<AuthStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const initialLoad = useRef(true);

  const refresh = useCallback(async () => {
    const showSpinner = initialLoad.current;
    if (showSpinner) setLoading(true);
    try {
      const next = await getAuth();
      setStatus(next);
      setError(null);
    } catch (err) {
      setStatus(null);
      setError(err instanceof Error ? err.message : "Could not load auth status.");
    } finally {
      if (showSpinner) {
        initialLoad.current = false;
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const login = useCallback(
    async (email: string | null, password: string, remember = false) => {
      await apiLogin(email, password, remember);
      await refresh();
    },
    [refresh],
  );

  const loginWithTelegram = useCallback(
    async (initData: string) => {
      await apiLoginTelegram(initData);
      await refresh();
    },
    [refresh],
  );

  const register = useCallback(
    async (name: string, email: string, password: string) => {
      await apiRegister(name, email, password);
      // Status is now registered/email_required; the login form must not use the stale value.
      await refresh();
    },
    [refresh],
  );

  const logout = useCallback(async () => {
    await apiLogout();
    await refresh();
  }, [refresh]);

  const value = useMemo(
    () => ({ status, loading, error, refresh, login, loginWithTelegram, register, logout }),
    [status, loading, error, refresh, login, loginWithTelegram, register, logout],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): UseAuthValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used within AuthProvider");
  }
  return ctx;
}

export function authErrorMessage(err: unknown): string {
  if (err instanceof ApiError) {
    return err.message;
  }
  if (err instanceof Error) {
    return err.message;
  }
  return "Something went wrong. Try again.";
}
