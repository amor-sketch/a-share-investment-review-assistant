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
import type { AuthStatus, User } from "../../types/auth";

interface AuthState {
  user: User | null;
  status: AuthStatus | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  setup: (email: string, password: string, loadDemoData: boolean) => Promise<void>;
  logout: () => Promise<void>;
  refresh: () => Promise<void>;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [status, setStatus] = useState<AuthStatus | null>(null);
  const [loading, setLoading] = useState(true);

  const loadUser = useCallback(async () => {
    let nextStatus: AuthStatus | null = null;
    try {
      nextStatus = await apiRequest<AuthStatus>("/auth/status");
      setStatus(nextStatus);
      if (nextStatus.needs_setup) {
        setUser(null);
        return;
      }
    } catch (error) {
      // Authentication can still be checked when the small public status
      // endpoint is temporarily unavailable or an older reverse proxy cached
      // a route table. A genuinely empty instance will expose status again on
      // the next load and route to first-run setup.
      console.error("无法读取实例初始化状态", error);
    }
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
      status,
      loading,
      login: async (email, password) => {
        const loggedIn = await apiRequest<User>("/auth/login", {
          method: "POST",
          body: JSON.stringify({ email, password }),
        });
        setUser(loggedIn);
      },
      setup: async (email, password, loadDemoData) => {
        const owner = await apiRequest<User>("/auth/setup", {
          method: "POST",
          body: JSON.stringify({ email, password, load_demo_data: loadDemoData }),
        });
        setStatus((current) =>
          current
            ? { ...current, needs_setup: false }
            : {
                needs_setup: false,
                public_registration_enabled: false,
                deployment_mode: "local",
              },
        );
        setUser(owner);
      },
      logout: async () => {
        await apiRequest("/auth/logout", { method: "POST" });
        setUser(null);
      },
      refresh: loadUser,
    }),
    [loadUser, loading, status, user],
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
