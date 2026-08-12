import { Navigate, Outlet, useLocation } from "react-router";

import { useAuth } from "./AuthProvider";

export function ProtectedRoute() {
  const { user, status, loading } = useAuth();
  const location = useLocation();
  if (loading) {
    return (
      <main className="grid min-h-[100dvh] place-items-center text-ink-600">
        正在确认登录状态
      </main>
    );
  }
  if (!user) {
    const from = `${location.pathname}${location.search}${location.hash}`;
    return (
      <Navigate
        to={status?.needs_setup ? "/auth/setup" : "/auth/login"}
        replace
        state={{ from }}
      />
    );
  }
  return <Outlet />;
}

export function AdminRoute() {
  const { user } = useAuth();
  if (!user?.is_admin) {
    return <Navigate to="/war-room" replace />;
  }
  return <Outlet />;
}
