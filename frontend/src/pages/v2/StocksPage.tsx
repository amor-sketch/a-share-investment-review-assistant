import {
  ArrowClockwise,
  CaretRight,
  ClockCounterClockwise,
  FolderOpen,
  MagnifyingGlass,
  SpinnerGap,
  WarningCircle,
} from "@phosphor-icons/react";
import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router";

import { apiRequest } from "../../services/api";
import type { Instrument } from "../../types/market";

type DossierScope = "all" | "held" | "other";
type DossierItem = {
  instrument: Instrument;
  is_held: boolean;
  quantity: string;
  total_cost: string;
  market_value: string | null;
  unrealized_pnl: string | null;
  holding_return: string | null;
  latest_price: string | null;
  market_date: string | null;
  portfolio_role: "FORWARD" | "MIDFIELD" | "DEFENSE" | null;
  judgment_status: "DRAFT" | "PUBLISHED" | null;
  valuation_status: "DRAFT" | "PUBLISHED" | null;
  position_plan_version: number | null;
  watchlisted: boolean;
  opportunity_status: string | null;
  record_types: string[];
  last_activity_at: string;
};
type DossierResponse = {
  held_count: number;
  other_count: number;
  items: DossierItem[];
  next_cursor: string | null;
};

const roleLabel = { FORWARD: "前锋", MIDFIELD: "中场", DEFENSE: "后卫" } as const;
const scopeOptions: { value: DossierScope; label: string }[] = [
  { value: "all", label: "全部档案" },
  { value: "held", label: "当前持仓" },
  { value: "other", label: "研究与历史" },
];

function readSavedState(): { query?: string; scope?: DossierScope } {
  try {
    return JSON.parse(sessionStorage.getItem("dossier-library-state") ?? "{}") as {
      query?: string;
      scope?: DossierScope;
    };
  } catch {
    return {};
  }
}

const money = (value: string | null) =>
  value == null
    ? "数据不足"
    : new Intl.NumberFormat("zh-CN", {
        style: "currency",
        currency: "CNY",
        maximumFractionDigits: 2,
      }).format(Number(value));
const number = (value: string) =>
  Number(value).toLocaleString("zh-CN", { maximumFractionDigits: 2 });
const percent = (value: string | null) =>
  value == null ? "数据不足" : `${(Number(value) * 100).toFixed(2)}%`;
const activityDate = (value: string) =>
  new Date(value).toLocaleDateString("zh-CN", { month: "2-digit", day: "2-digit" });

function DossierBadges({ item }: { item: DossierItem }) {
  return (
    <div className="dossier-badges">
      {item.judgment_status && (
        <span className={item.judgment_status === "PUBLISHED" ? "is-ready" : ""}>
          判断{item.judgment_status === "PUBLISHED" ? "正式" : "草稿"}
        </span>
      )}
      {item.valuation_status && (
        <span className={item.valuation_status === "PUBLISHED" ? "is-ready" : ""}>
          估值{item.valuation_status === "PUBLISHED" ? "正式" : "草稿"}
        </span>
      )}
      {item.position_plan_version && <span className="is-ready">计划 v{item.position_plan_version}</span>}
      {!item.judgment_status && !item.valuation_status && !item.position_plan_version && (
        <span>{item.is_held ? "待补研究" : "历史记录"}</span>
      )}
    </div>
  );
}

function DossierRow({ item, rememberScroll }: { item: DossierItem; rememberScroll: () => void }) {
  const pnl = Number(item.unrealized_pnl ?? 0);
  return (
    <Link
      className="dossier-row"
      to={`/tools/stocks/${item.instrument.id}`}
      onClick={rememberScroll}
      aria-label={`打开${item.instrument.name}个股档案`}
    >
      <div className="dossier-security">
        <strong>{item.instrument.name}</strong>
        <span>{item.instrument.canonical_code}</span>
      </div>
      <div className="dossier-position">
        <strong>{item.is_held ? `${number(item.quantity)} 股` : "当前未持有"}</strong>
        <span>{item.is_held ? money(item.market_value) : "保留研究与历史记录"}</span>
      </div>
      <div className={`dossier-pnl ${pnl > 0 ? "positive" : pnl < 0 ? "negative" : ""}`}>
        <strong>{item.is_held ? money(item.unrealized_pnl) : "不适用"}</strong>
        <span>{item.is_held ? percent(item.holding_return) : "持仓收益"}</span>
      </div>
      <div className="dossier-role">
        <strong>{item.portfolio_role ? roleLabel[item.portfolio_role] : "未定位"}</strong>
        <span>组合分类</span>
      </div>
      <DossierBadges item={item} />
      <div className="dossier-activity">
        <strong>{activityDate(item.last_activity_at)}</strong>
        <span>最近活动</span>
      </div>
      <CaretRight className="dossier-enter" size={17} aria-hidden />
    </Link>
  );
}

function DossierGroup({
  title,
  note,
  items,
  rememberScroll,
}: {
  title: string;
  note: string;
  items: DossierItem[];
  rememberScroll: () => void;
}) {
  if (!items.length) return null;
  return (
    <section className="dossier-group" aria-labelledby={`dossier-${title}`}>
      <header>
        <div>
          <h2 id={`dossier-${title}`}>{title}</h2>
          <p>{note}</p>
        </div>
        <span>{items.length} 只</span>
      </header>
      <div className="dossier-columns" aria-hidden>
        <span>股票</span><span>持仓</span><span>浮动盈亏</span><span>定位</span><span>档案状态</span><span>更新</span><span />
      </div>
      <div>{items.map((item) => <DossierRow key={item.instrument.id} item={item} rememberScroll={rememberScroll} />)}</div>
    </section>
  );
}

function DossierSkeleton() {
  return <div className="dossier-skeleton" aria-label="正在读取个股档案">{Array.from({ length: 6 }).map((_, index) => <div key={index} />)}</div>;
}

export function StocksPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const savedState = useMemo(readSavedState, []);
  const initialScope = searchParams.get("scope") ?? savedState.scope;
  const [query, setQuery] = useState(searchParams.get("q") ?? savedState.query ?? "");
  const [debouncedQuery, setDebouncedQuery] = useState(query.trim());
  const [scope, setScope] = useState<DossierScope>(
    initialScope === "held" || initialScope === "other" ? initialScope : "all",
  );
  const restoredScroll = useRef(false);

  useEffect(() => {
    const timer = window.setTimeout(() => setDebouncedQuery(query.trim()), 180);
    return () => window.clearTimeout(timer);
  }, [query]);

  useEffect(() => {
    const next = new URLSearchParams();
    if (query.trim()) next.set("q", query.trim());
    if (scope !== "all") next.set("scope", scope);
    setSearchParams(next, { replace: true });
    sessionStorage.setItem("dossier-library-state", JSON.stringify({ query, scope }));
  }, [query, scope, setSearchParams]);

  const dossiers = useInfiniteQuery({
    queryKey: ["dossiers", debouncedQuery, scope],
    initialPageParam: "0",
    queryFn: ({ pageParam }) => apiRequest<DossierResponse>(
      `/dossiers?query=${encodeURIComponent(debouncedQuery)}&scope=${scope}&cursor=${pageParam}&limit=50`,
    ),
    getNextPageParam: (lastPage) => lastPage.next_cursor ?? undefined,
  });
  const market = useQuery({
    queryKey: ["dossier-market-search", debouncedQuery],
    queryFn: () => apiRequest<Instrument[]>(`/stocks/search?q=${encodeURIComponent(debouncedQuery)}&limit=10`),
    enabled: debouncedQuery.length > 0,
  });
  const items = useMemo(
    () => dossiers.data?.pages.flatMap((page) => page.items) ?? [],
    [dossiers.data],
  );
  const existingIds = useMemo(() => new Set(items.map((item) => item.instrument.id)), [items]);
  const marketItems = (market.data ?? []).filter((item) => !existingIds.has(item.id));
  const held = items.filter((item) => item.is_held);
  const other = items.filter((item) => !item.is_held);
  const counts = dossiers.data?.pages[0] ?? { held_count: 0, other_count: 0 };

  useEffect(() => {
    if (!dossiers.data || restoredScroll.current) return;
    restoredScroll.current = true;
    const top = Number(sessionStorage.getItem("dossier-library-scroll") ?? 0);
    if (top > 0) window.requestAnimationFrame(() => window.scrollTo({ top }));
  }, [dossiers.data]);

  const rememberScroll = () => sessionStorage.setItem("dossier-library-scroll", String(window.scrollY));

  return <>
    <header className="mb-5">
      <p className="eyebrow">PRO TOOL 02</p>
      <h1 className="page-title">个股档案</h1>
      <p className="page-subtitle">直接打开已有档案，也可以搜索全市场股票开始新的研究。</p>
    </header>

    <section className="dossier-search-panel" aria-label="搜索个股档案">
      <label>
        {market.isFetching || dossiers.isFetching ? <SpinnerGap className="animate-spin" size={19} aria-hidden /> : <MagnifyingGlass size={19} aria-hidden />}
        <input
          autoFocus
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="搜索已有档案或全市场股票"
          aria-label="搜索已有档案或全市场股票"
        />
        {query && <button type="button" onClick={() => setQuery("")}>清除</button>}
      </label>
      <nav aria-label="档案范围">
        {scopeOptions.map((option) => <button key={option.value} type="button" className={scope === option.value ? "active" : ""} onClick={() => setScope(option.value)}>{option.label}{option.value === "held" ? ` ${counts.held_count}` : option.value === "other" ? ` ${counts.other_count}` : ""}</button>)}
      </nav>
    </section>

    {dossiers.isLoading ? <DossierSkeleton /> : dossiers.isError ? (
      <section className="dossier-message error">
        <WarningCircle size={28} weight="duotone" />
        <h2>档案列表暂时不可用</h2>
        <p>已有记录没有丢失，请重新加载。</p>
        <button type="button" className="button-secondary" onClick={() => dossiers.refetch()}><ArrowClockwise size={15} />重新加载</button>
      </section>
    ) : <>
      {(scope === "all" || scope === "held") && <DossierGroup title="当前持仓" note="按账户事实合并，点击股票直接进入工作界面" items={held} rememberScroll={rememberScroll} />}
      {(scope === "all" || scope === "other") && <DossierGroup title="研究与历史" note="包含研究记录、计划、关注和已经结束的持仓周期" items={other} rememberScroll={rememberScroll} />}
      {!items.length && !debouncedQuery && <section className="dossier-message"><FolderOpen size={30} weight="duotone" /><h2>还没有个股档案</h2><p>在上方搜索股票。加入关注或保存第一条研究记录后，它会自动出现在这里。</p></section>}
      {!items.length && debouncedQuery && <section className="dossier-message compact"><ClockCounterClockwise size={26} /><h2>已有档案没有匹配项</h2><p>你仍然可以从下面的全市场结果打开股票。</p></section>}
      {dossiers.hasNextPage && <div className="dossier-load-more"><button type="button" className="button-secondary" disabled={dossiers.isFetchingNextPage} onClick={() => dossiers.fetchNextPage()}>{dossiers.isFetchingNextPage ? "正在加载" : "加载更多档案"}</button></div>}
    </>}

    {debouncedQuery && <section className="market-results">
      <header><div><h2>全市场搜索</h2><p>打开未建档股票不会自动生成空档案</p></div><span>{marketItems.length} 个结果</span></header>
      {market.isLoading ? <DossierSkeleton /> : market.isError ? <div className="market-empty">全市场搜索暂时不可用</div> : marketItems.length ? <div className="market-result-grid">{marketItems.map((item) => <Link key={item.id} to={`/tools/stocks/${item.id}`} onClick={rememberScroll}><span><strong>{item.name}</strong><small>{item.canonical_code}</small></span><span>{item.security_type === "ETF" ? "ETF" : "股票"}<CaretRight size={15} /></span></Link>)}</div> : <div className="market-empty">全市场没有其他匹配股票</div>}
    </section>}
  </>;
}
