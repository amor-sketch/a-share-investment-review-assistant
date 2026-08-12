import { ArrowLeft, ShieldCheck, SignOut } from "@phosphor-icons/react";
import { Link, Outlet, useNavigate } from "react-router";

import { useAuth } from "../features/auth/AuthProvider";

export function AdminShell() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  async function handleLogout() {
    await logout();
    navigate("/auth/login", { replace: true });
  }

  return (
    <div className="min-h-[100dvh] bg-canvas">
      <header className="border-b border-line bg-jade-700 text-paper">
        <div className="mx-auto flex min-h-16 max-w-[1280px] items-center justify-between gap-4 px-4 sm:px-7">
          <div className="flex items-center gap-3">
            <ShieldCheck size={24} weight="duotone" aria-hidden />
            <div>
              <p className="m-0 text-sm font-semibold">实例管理后台</p>
              <p className="m-0 text-xs text-white/60">
                数据源、后台任务与规则版本
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <Link
              to="/today"
              className="inline-flex min-h-10 items-center gap-2 rounded-lg px-3 text-sm font-medium text-white/80 hover:bg-white/10"
            >
              <ArrowLeft size={16} aria-hidden />
              返回工作台
            </Link>
            <button
              type="button"
              onClick={() => void handleLogout()}
              className="inline-flex min-h-10 items-center gap-2 rounded-lg px-3 text-sm font-medium text-white/80 hover:bg-white/10"
            >
              <SignOut size={16} aria-hidden />
              退出
            </button>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-[1280px] px-4 py-7 sm:px-7">
        <p className="mb-6 mt-0 text-xs text-ink-600">{user?.email}</p>
        <Outlet />
      </main>
    </div>
  );
}
