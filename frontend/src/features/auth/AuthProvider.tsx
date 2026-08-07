import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

import { ApiError, apiRequest } from "../../services/api";
import type { User } from "../../types/auth";

interface AuthState {
  user: User | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  refresh: () => Promise<void>;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  const loadUser = useCallback(async () => {
    try {
      setUser(await apiRequest<User>("/auth/me"));
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        try {
          await apiRequest<User>("/auth/refresh", { method: "POST" });
          setUser(await apiRequest<User>("/auth/me"));
          return;
        } catch {
          setUser(null);
          return;
        }
      }
      console.error("无法读取当前用户", error);
      setUser(null);
    }
  }, []);

  useEffect(() => {
    void loadUser().finally(() => setLoading(false));
  }, [loadUser]);

  const value = useMemo<AuthState>(
    () => ({
      user,
      loading,
      login: async (email, password) => {
        const loggedIn = await apiRequest<User>("/auth/login", {
          method: "POST",
          body: JSON.stringify({ email, password }),
        });
        setUser(loggedIn);
      },
      logout: async () => {
        await apiRequest("/auth/logout", { method: "POST" });
        setUser(null);
      },
      refresh: loadUser,
    }),
    [loadUser, loading, user],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth must be used within AuthProvider");
  }
  return context;
}
