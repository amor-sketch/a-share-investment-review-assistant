import {
  Bell,
  Binoculars,
  BookOpenText,
  CalendarCheck,
  ChartPieSlice,
  GearSix,
  House,
  ShieldCheck,
  SignOut,
  UploadSimple,
} from "@phosphor-icons/react";
import { NavLink, Outlet, useNavigate } from "react-router";
import { useQuery } from "@tanstack/react-query";

import { useAuth } from "../features/auth/AuthProvider";
import { StockSearch } from "../features/stocks/StockSearch";
import { apiRequest } from "../services/api";

const primaryNav = [
  { to: "/today", label: "今日", icon: House },
  { to: "/watchlist", label: "自选", icon: Binoculars },
  { to: "/portfolio", label: "组合", icon: ChartPieSlice },
  { to: "/review/investments", label: "复盘", icon: CalendarCheck },
];

const secondaryNav = [
  { to: "/notifications", label: "通知", icon: Bell },
  { to: "/imports", label: "数据导入", icon: UploadSimple },
  { to: "/settings/profile", label: "个人设置", icon: GearSix },
  { to: "/help", label: "帮助与反馈", icon: BookOpenText },
];

function NavItem({
  to,
  label,
  icon: Icon,
}: (typeof primaryNav)[number]) {
  return (
    <NavLink
      to={to}
      className={({ isActive }) =>
        `flex min-h-11 items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
          isActive
            ? "bg-jade-100 text-jade-700"
            : "text-ink-600 hover:bg-white/70 hover:text-ink-950"
        }`
      }
    >
      <Icon size={20} weight="duotone" aria-hidden />
      <span>{label}</span>
    </NavLink>
  );
}

export function AppShell() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const notificationSummary = useQuery({
    queryKey: ["notification-summary"],
    queryFn: () => apiRequest<{ unread_count: number }>("/notifications/summary"),
    refetchInterval: 60_000,
  });

  async function handleLogout() {
    await logout();
    navigate("/auth/login", { replace: true });
  }

  return (
    <div className="min-h-[100dvh] md:grid md:grid-cols-[232px_1fr]">
      <aside className="fixed inset-y-0 left-0 z-20 hidden w-[232px] border-r border-line bg-paper/95 px-4 py-5 backdrop-blur md:flex md:flex-col">
        <div className="mb-8 flex items-center gap-3 px-2">
          <span className="grid h-9 w-9 place-items-center rounded-xl bg-jade-700 text-sm font-semibold text-white">
            复
          </span>
          <div>
            <p className="m-0 text-sm font-semibold">投资复盘助手</p>
            <p className="m-0 text-xs text-ink-600">A股个人投资工作台</p>
          </div>
        </div>
        <nav className="space-y-1" aria-label="主导航">
          {primaryNav.map((item) => <NavItem key={item.to} {...item} />)}
        </nav>
        <div className="my-5 h-px bg-line" />
        <nav className="space-y-1" aria-label="辅助导航">
          {secondaryNav.map((item) => <NavItem key={item.to} {...item} />)}
          {user?.is_admin && (
            <NavItem to="/admin" label="管理后台" icon={ShieldCheck} />
          )}
        </nav>
        <div className="mt-auto border-t border-line pt-4">
          <p className="truncate px-2 text-xs text-ink-600">{user?.email}</p>
          <button
            type="button"
            onClick={() => void handleLogout()}
            className="mt-2 flex min-h-11 w-full items-center gap-3 rounded-lg px-3 text-sm text-ink-600 hover:bg-white hover:text-ink-950"
          >
            <SignOut size={19} aria-hidden />
            退出登录
          </button>
        </div>
      </aside>
      <div className="min-w-0 md:col-start-2">
        <header className="sticky top-0 z-10 flex h-16 items-center justify-between border-b border-line bg-canvas/90 px-4 backdrop-blur sm:px-7">
          <div className="flex items-center gap-2 md:hidden">
            <span className="grid h-8 w-8 place-items-center rounded-lg bg-jade-700 text-xs font-semibold text-white">复</span>
            <span className="text-sm font-semibold">投资复盘助手</span>
          </div>
          <div className="hidden w-full max-w-lg md:block">
            <StockSearch placeholder="搜索股票代码、名称或拼音" />
          </div>
          <NavLink
            to="/notifications"
            aria-label="查看通知"
            className="relative grid h-10 w-10 place-items-center rounded-lg text-ink-600 hover:bg-white"
          >
            <Bell size={20} weight="duotone" />
            {(notificationSummary.data?.unread_count ?? 0) > 0 && (
              <span className="absolute right-1.5 top-1.5 size-2 rounded-full bg-red-600" />
            )}
          </NavLink>
        </header>
        <main className="mx-auto w-full max-w-[1440px] px-4 pb-24 pt-7 sm:px-7 md:pb-10">
          <Outlet />
        </main>
      </div>
      <nav className="fixed inset-x-0 bottom-0 z-30 grid grid-cols-4 border-t border-line bg-paper/95 px-2 pb-[max(0.4rem,env(safe-area-inset-bottom))] pt-1 backdrop-blur md:hidden" aria-label="移动端主导航">
        {primaryNav.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            className={({ isActive }) =>
              `flex min-h-14 flex-col items-center justify-center gap-1 text-xs font-medium ${
                isActive ? "text-jade-700" : "text-ink-600"
              }`
            }
          >
            <Icon size={21} weight="duotone" aria-hidden />
            {label}
          </NavLink>
        ))}
      </nav>
    </div>
  );
}
