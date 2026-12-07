"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

import { apiFetch, clearToken, setToken } from "@/lib/api-client";
import type { User } from "@/lib/types";
interface AuthContextValue {
  user: User | null;
  token: string | null;
  ready: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string, displayName?: string) => Promise<void>;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [token, setTokenState] = useState<string | null>(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    let cancelled = false;
    async function bootstrap() {
      try {
        const user = await apiFetch<User>("/auth/me");
        if (!cancelled) setUser(user);
      } catch {
        if (!cancelled) setUser(null);
      } finally {
        if (!cancelled) setReady(true);
      }
    }
    void bootstrap();
    return () => {
      cancelled = true;
    };
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const data = await apiFetch<{ access_token: string; token_type: string }>("/auth/login", {
      method: "POST",
      body: { email, password },
    });
    setTokenState(data.access_token);
    setToken(data.access_token);
    setUser(await apiFetch<User>("/auth/me"));
  }, []);

  const register = useCallback(async (email: string, password: string, displayName?: string) => {
    const data = await apiFetch<{ access_token: string; token_type: string }>("/auth/register", {
      method: "POST",
      body: { email, password, display_name: displayName },
    });
    setTokenState(data.access_token);
    setToken(data.access_token);
    setUser(await apiFetch<User>("/auth/me"));
  }, []);

  const logout = useCallback(() => {
    clearToken();
    setTokenState(null);
    setUser(null);
  }, []);

  const value = useMemo(
    () => ({ user, token, ready, login, register, logout }),
    [user, token, ready, login, register, logout],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used within AuthProvider");
  return context;
}
