import {
  Bell,
  BookOpenText,
  Brain,
  Briefcase,
  CaretRight,
  ClipboardText,
  Clock,
  Crosshair,
  Database,
  GearSix,
  ListChecks,
  MagnifyingGlass,
  ShieldWarning,
  ShieldCheck,
  SignOut,
  SquaresFour,
  Toolbox,
  X,
} from "@phosphor-icons/react";
import { useQuery } from "@tanstack/react-query";
import { useCallback, useEffect, useRef, useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router";

import { useAuth } from "../features/auth/AuthProvider";
import { useMarketStatus } from "../features/market/realtime";
import { StockSearch } from "../features/stocks/StockSearch";
import { apiRequest } from "../services/api";

const dailyNav = [
  { to: "/war-room", label: "作战室", icon: Crosshair },
  { to: "/risk", label: "风险", icon: ShieldWarning },
  { to: "/today", label: "今日", icon: ListChecks },
  { to: "/review", label: "复盘", icon: ClipboardText },
];

const tools = [
  { to: "/tools/opportunities", label: "机会池", note: "发现、等待价格与长期观察", icon: SquaresFour },
  { to: "/tools/stocks", label: "个股档案", note: "判断、估值与计划", icon: Briefcase },
  { to: "/tools/memory", label: "投资记忆", note: "个股时间线与随手记录", icon: Brain },
  { to: "/tools/trade-reviews", label: "交易复盘", note: "逐笔成交结果与纪律", icon: BookOpenText },
  { to: "/tools/account-facts", label: "账户事实", note: "成交、资金与对账", icon: Database },
];

function DailyLink({ to, label, icon: Icon }: (typeof dailyNav)[number]) {
  return (
    <NavLink to={to} className={({ isActive }) => `nav-daily ${isActive ? "nav-daily-active" : ""}`}>
      <Icon size={19} weight="duotone" aria-hidden />
      <span>{label}</span>
    </NavLink>
  );
}

function ToolPanel({ open, close }: { open: boolean; close: () => void }) {
  const panelRef = useRef<HTMLDivElement>(null);
  const location = useLocation();

  useEffect(() => close(), [location.pathname, close]);
  useEffect(() => {
    if (!open) return;
    const previous = document.activeElement as HTMLElement | null;
    panelRef.current?.querySelector<HTMLElement>("a")?.focus();
    function handleKey(event: KeyboardEvent) {
      if (event.key === "Escape") close();
      if (event.key !== "Tab" || !panelRef.current) return;
      const focusable = [...panelRef.current.querySelectorAll<HTMLElement>('a,button,[tabindex]:not([tabindex="-1"])')];
      if (!focusable.length) return;
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    }
    document.addEventListener("keydown", handleKey);
    return () => {
      document.removeEventListener("keydown", handleKey);
      previous?.focus();
    };
  }, [open, close]);

  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 bg-ink-950/35 backdrop-blur-[2px] md:left-[216px]" role="presentation" onMouseDown={close}>
      <div ref={panelRef} role="dialog" aria-modal="true" aria-labelledby="tool-title" className="tool-panel" onMouseDown={(event) => event.stopPropagation()}>
        <div className="flex items-start justify-between border-b border-line bg-canvas/60 px-5 py-4">
          <div>
            <p className="eyebrow">DEEP WORK</p>
            <h2 id="tool-title" className="m-0 text-lg font-semibold">专业工具</h2>
          </div>
          <button type="button" className="icon-button" onClick={close} aria-label="关闭专业工具"><X size={20} /></button>
        </div>
        <nav className="grid gap-px bg-line sm:grid-cols-2" aria-label="专业工具">
          {tools.map(({ to, label, note, icon: Icon }) => (
            <NavLink key={to} to={to} className="group flex min-h-24 items-start gap-3 bg-paper p-4 transition-colors hover:bg-blue-50">
              <span className="mt-0.5 grid size-9 shrink-0 place-items-center rounded-lg border border-line bg-canvas text-jade-700"><Icon size={19} weight="duotone" /></span>
              <span className="min-w-0"><span className="block text-sm font-semibold text-ink-950">{label}</span><span className="mt-1 block text-xs leading-5 text-ink-600">{note}</span></span>
              <CaretRight className="ml-auto mt-2 text-slate-400 group-hover:text-jade-700" size={16} />
            </NavLink>
          ))}
        </nav>
      </div>
    </div>
  );
}

export function AppShell() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [toolsOpen, setToolsOpen] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const closeTools = useCallback(() => setToolsOpen(false), []);
  const notificationSummary = useQuery({ queryKey: ["notification-summary"], queryFn: () => apiRequest<{ unread_count: number }>("/notifications/summary"), refetchInterval: 60_000 });
  const marketStatus = useMarketStatus();

  useEffect(() => {
    function shortcut(event: KeyboardEvent) {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setSearchOpen(true);
      }
    }
    document.addEventListener("keydown", shortcut);
    return () => document.removeEventListener("keydown", shortcut);
  }, []);

  async function handleLogout() {
    await logout();
    navigate("/auth/login", { replace: true });
  }

  return (
    <div className="min-h-[100dvh] bg-canvas md:grid md:grid-cols-[216px_1fr]">
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-[216px] flex-col border-r border-line bg-[#ebe7df] text-ink-950 md:flex">
        <div className="border-b border-line px-5 py-5"><div className="flex items-center gap-3"><span className="grid size-9 place-items-center rounded-lg bg-jade-700 text-paper shadow-sm"><ShieldCheck size={20} weight="duotone" /></span><div className="min-w-0"><p className="m-0 text-sm font-semibold text-ink-950">投律</p><p className="m-0 mt-0.5 whitespace-nowrap text-[9px] text-ink-600">个人投资纪律与复盘系统</p></div></div></div>
        <nav className="space-y-1 px-3 py-5" aria-label="日常模块">{dailyNav.map((item) => <DailyLink key={item.to} {...item} />)}</nav>
        <div className="mt-auto px-3 pb-3">
          <button type="button" onClick={() => setToolsOpen(true)} className="flex min-h-11 w-full items-center gap-3 rounded-lg border border-jade-700 bg-jade-700 px-3 text-sm font-semibold text-paper transition hover:bg-jade-600"><Toolbox size={19} weight="duotone" />专业工具<CaretRight className="ml-auto" size={15} /></button>
          <div className="mt-3 border-t border-line pt-3"><p className="truncate px-2 text-[11px] text-ink-600">{user?.email}</p><button type="button" onClick={() => void handleLogout()} className="mt-1 flex min-h-10 w-full items-center gap-3 rounded-lg px-2 text-xs text-ink-600 hover:bg-paper hover:text-jade-700"><SignOut size={17} />退出登录</button></div>
        </div>
      </aside>
      <div className="min-w-0 md:col-start-2">
        <header className="sticky top-0 z-20 flex h-14 items-center gap-3 border-b border-line bg-paper/95 px-4 backdrop-blur sm:px-6">
          <button type="button" className="icon-button mobile-only md:hidden" aria-label="打开专业工具" onClick={() => setToolsOpen(true)}><Toolbox size={20} /></button>
          <div className="hidden max-w-xl flex-1 md:block"><StockSearch placeholder="搜索股票代码、名称或拼音" /></div>
          <button type="button" onClick={() => setSearchOpen(true)} className="flex min-h-9 flex-1 items-center gap-2 rounded-lg border border-line bg-canvas px-3 text-left text-sm text-ink-600 md:hidden"><MagnifyingGlass size={17} />搜索股票</button>
          <span className="ml-auto hidden items-center gap-1.5 font-mono text-[11px] text-ink-600 lg:flex">
            <Clock size={14} />
            {marketStatus.data?.enabled
              ? marketStatus.data.mode === "STOPPED"
                ? "iFinD额度已用尽 · 日线回退"
                : `iFinD行情 · ${marketStatus.data.refresh_seconds ?? 60}秒刷新`
              : "行情未启用 · 使用最近日线"}
          </span>
          <NavLink to="/settings/profile" className="icon-button" aria-label="个人设置"><GearSix size={19} /></NavLink>
          <NavLink to="/notifications" className="icon-button relative" aria-label="查看通知"><Bell size={19} />{(notificationSummary.data?.unread_count ?? 0) > 0 && <span className="absolute right-1 top-1 size-1.5 bg-blue-600" />}</NavLink>
        </header>
        <main className="mx-auto w-full max-w-[1600px] px-4 pb-24 pt-5 sm:px-6 md:pb-8"><Outlet /></main>
      </div>
      <nav className="fixed inset-x-0 bottom-0 z-30 grid grid-cols-4 border-t border-line bg-paper px-1 pb-[max(0.25rem,env(safe-area-inset-bottom))] md:hidden" aria-label="移动端日常模块">{dailyNav.map(({ to, label, icon: Icon }) => <NavLink key={to} to={to} className={({ isActive }) => `flex min-h-14 flex-col items-center justify-center gap-1 text-[11px] font-medium ${isActive ? "text-jade-700" : "text-ink-600"}`}><Icon size={20} weight={location.pathname === to ? "fill" : "regular"} />{label}</NavLink>)}</nav>
      <ToolPanel open={toolsOpen} close={closeTools} />
      {searchOpen && <div className="fixed inset-0 z-[60] bg-ink-950/40 p-4 pt-[12vh]" onMouseDown={() => setSearchOpen(false)}><div className="mx-auto max-w-xl rounded-xl border border-line bg-paper p-4 shadow-2xl" onMouseDown={(event) => event.stopPropagation()}><div className="mb-3 flex items-center justify-between"><span className="text-xs font-semibold text-ink-600">全局股票搜索</span><button className="icon-button" onClick={() => setSearchOpen(false)} aria-label="关闭搜索"><X size={18} /></button></div><StockSearch autoFocus onSelect={(stock) => { setSearchOpen(false); navigate(`/tools/stocks/${stock.id}`); }} /></div></div>}
    </div>
  );
}
