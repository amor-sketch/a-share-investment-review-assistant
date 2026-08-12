import {
  ArrowLeft,
  Bell,
  BellRinging,
  BookOpenText,
  CalendarBlank,
  CaretRight,
  ChartLineUp,
  Check,
  ClockCounterClockwise,
  Coins,
  Plus,
  Receipt,
  SealCheck,
  Target,
  TrendDown,
  TrendUp,
  WarningCircle,
  Wallet,
} from "@phosphor-icons/react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { Link, useParams, useSearchParams } from "react-router";

import { JudgmentPanel } from "../../features/decisions/JudgmentPanel";
import { MemoryTimeline } from "../../features/memory/MemoryTimeline";
import { ValuationPanel } from "../../features/decisions/ValuationPanel";
import { StockSearch } from "../../features/stocks/StockSearch";
import { ApiError, apiRequest } from "../../services/api";
import type { TodayData } from "../../types/decisions";
import type { InstrumentDetail, WatchlistItem } from "../../types/market";
import type { Position } from "../../types/portfolio";

type WorkspaceTab = "overview" | "timeline" | "research" | "reminders" | "holdings";
type ResearchView = "judgment" | "valuation";
type FlowView = "positions" | "trades" | "cash";

type Snapshot = {
  instrument_id: string;
  latest_price: string | null;
  market_date: string | null;
  quote_at: string | null;
  quote_status: string;
  quote_fallback: boolean;
  quantity: string;
  sellable_quantity: string;
  average_cost: string;
  total_cost: string;
  market_value: string | null;
  unrealized_pnl: string | null;
  holding_return: string | null;
  portfolio_weight: string | null;
  realized_pnl: string;
  account_count: number;
};

type Valuation = {
  id: string;
  bear_price: string;
  base_price: string;
  bull_price: string;
  rationale: string;
  source_note: string;
  valid_until: string | null;
  draft_version: number;
  published_version_count: number;
  versions: { id: string; version_no: number; bear_price: string; base_price: string; bull_price: string; created_at: string }[];
};

type PositionPlanLevelStatus = "UNTRIGGERED" | "TRIGGERED" | "EXECUTED" | "IGNORED";
type PortfolioRole = "FORWARD" | "MIDFIELD" | "DEFENSE";
type PositionPlanLevel = {
  id: string | null;
  side: "BUY" | "SELL";
  level_no: number;
  price: string | null;
  quantity: string | null;
  status: PositionPlanLevelStatus;
  trigger_id: string | null;
  confirmation_status: string | null;
};
type PositionPlan = {
  id: string | null;
  instrument_id: string;
  version: number;
  portfolio_role: PortfolioRole | null;
  target_quantity: string;
  target_weight: string;
  levels: PositionPlanLevel[];
  updated_at: string | null;
};
type PositionPlanForm = {
  portfolio_role: PortfolioRole | "";
  target_quantity: string;
  target_weight_percent: string;
  levels: PositionPlanLevel[];
};

type DailyTask = {
  id: string;
  instrument_id: string | null;
  title: string;
  detail: string;
  due_at: string;
  status: string;
  is_mandatory: boolean;
};

type TodayOverview = {
  must_handle: DailyTask[];
  today_plan: DailyTask[];
  backlog_count: number;
  system_counts: { expired_plans: number; unconfirmed_triggers: number };
};

type AccountFacts = {
  accounts: { id: string; name: string; summary: { cash: string; market_value: string; total_assets: string } }[];
  trades: {
    id: string;
    account_id: string;
    trade_date: string;
    executed_at: string;
    side: "BUY" | "SELL";
    price: string;
    quantity: string;
    gross_amount: string;
    total_fees: string;
    net_cash_amount: string;
    reversed: boolean;
    instrument: { id: string; name: string; canonical_code: string };
  }[];
  ledger_entries: {
    id: string;
    account_id: string;
    entry_type: string;
    amount: string;
    occurred_at: string;
    description: string;
    reversed: boolean;
    instrument: { id: string; name: string; canonical_code: string } | null;
  }[];
};

const tabs: { key: WorkspaceTab; label: string; icon: typeof Target }[] = [
  { key: "overview", label: "总览", icon: ChartLineUp },
  { key: "timeline", label: "时间线", icon: ClockCounterClockwise },
  { key: "research", label: "深度研究", icon: BookOpenText },
  { key: "reminders", label: "提醒", icon: Bell },
  { key: "holdings", label: "持仓与流水", icon: Wallet },
];

const legacyTabMap: Record<string, WorkspaceTab> = {
  overview: "overview",
  history: "timeline",
  judgment: "research",
  valuation: "research",
  plan: "overview",
  materials: "research",
  position: "holdings",
};

const researchTabMap: Record<string, ResearchView> = {
  judgment: "judgment",
  valuation: "valuation",
};

const boardLabel = { MAIN: "主板", CHINEXT: "创业板", STAR: "科创板" } as const;
const levelStatusLabel: Record<PositionPlanLevelStatus, string> = { UNTRIGGERED: "未触发", TRIGGERED: "已触发", EXECUTED: "已执行", IGNORED: "已忽略" };
const entryLabel: Record<string, string> = {
  TRADE_GROSS: "成交金额",
  COMMISSION: "佣金",
  TRANSFER_FEE: "过户费",
  STAMP_DUTY: "印花税",
  OTHER_FEE: "其他费用",
  DIVIDEND: "税后分红",
  CASH_DEPOSIT: "资金转入",
  CASH_WITHDRAWAL: "资金转出",
};

const money = (value: string | null | undefined, digits = 2) =>
  value == null
    ? "数据不足"
    : new Intl.NumberFormat("zh-CN", { style: "currency", currency: "CNY", maximumFractionDigits: digits }).format(Number(value));
const number = (value: string | null | undefined) => value == null ? "数据不足" : Number(value).toLocaleString("zh-CN", { maximumFractionDigits: 2 });
const percent = (value: string | null | undefined) => value == null ? "数据不足" : `${(Number(value) * 100).toFixed(2)}%`;
const dateTime = (value: string) => new Date(value).toLocaleString("zh-CN", { month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" });

function Metric({ label, value, note, tone }: { label: string; value: string; note: string; tone?: "positive" | "negative" }) {
  return <div className="stock-metric"><p>{label}</p><strong className={tone === "positive" ? "text-red-700" : tone === "negative" ? "text-emerald-700" : ""}>{value}</strong><span>{note}</span></div>;
}

function Panel({ title, meta, children, className = "" }: { title: string; meta?: ReactNode; children: ReactNode; className?: string }) {
  return <section className={`data-panel ${className}`}><div className="panel-head"><h2 className="panel-title">{title}</h2>{meta}</div>{children}</section>;
}

function Empty({ icon: Icon, title, detail, action }: { icon: typeof Target; title: string; detail: string; action?: ReactNode }) {
  return <div className="empty-state"><Icon className="mx-auto text-red-700" size={26} weight="duotone" /><p className="mb-0 mt-3 text-sm font-semibold text-slate-800">{title}</p><p className="mx-auto mb-0 mt-1 max-w-md text-xs leading-5">{detail}</p>{action}</div>;
}

export function StockDetailPage() {
  const { instrumentId = "" } = useParams();
  const [searchParams, setSearchParams] = useSearchParams();
  const queryClient = useQueryClient();
  const requestedTab = searchParams.get("tab") ?? "overview";
  const activeTab = legacyTabMap[requestedTab] ?? (tabs.some((item) => item.key === requestedTab) ? requestedTab as WorkspaceTab : "overview");
  const initialResearchView = researchTabMap[requestedTab] ?? "judgment";
  const [researchView, setResearchView] = useState<ResearchView>(initialResearchView);

  const stock = useQuery({ queryKey: ["stock", instrumentId], queryFn: () => apiRequest<InstrumentDetail>(`/stocks/${instrumentId}`), enabled: Boolean(instrumentId) });
  const snapshot = useQuery({ queryKey: ["stock-snapshot", instrumentId], queryFn: () => apiRequest<Snapshot>(`/stocks/${instrumentId}/snapshot`), enabled: Boolean(instrumentId) });
  const valuation = useQuery({ queryKey: ["valuation", instrumentId], queryFn: () => apiRequest<Valuation>(`/stocks/${instrumentId}/valuation`), enabled: Boolean(instrumentId), retry: false });
  const positions = useQuery({ queryKey: ["positions", instrumentId], queryFn: () => apiRequest<Position[]>(`/positions?instrument_id=${instrumentId}`), enabled: Boolean(instrumentId) && activeTab === "holdings" });
  const accountFacts = useQuery({ queryKey: ["account-facts"], queryFn: () => apiRequest<AccountFacts>("/account-facts"), enabled: activeTab === "holdings" });
  const today = useQuery({ queryKey: ["today"], queryFn: () => apiRequest<TodayOverview>("/today"), enabled: activeTab === "reminders" });
  const decisionTasks = useQuery({ queryKey: ["decision-tasks"], queryFn: () => apiRequest<TodayData>("/decision-tasks"), enabled: activeTab === "reminders" });

  const add = useMutation({
    mutationFn: () => apiRequest<WatchlistItem>("/watchlist", { method: "POST", body: JSON.stringify({ instrument_id: instrumentId }) }),
    onSuccess: async () => Promise.all([queryClient.invalidateQueries({ queryKey: ["stock", instrumentId] }), queryClient.invalidateQueries({ queryKey: ["watchlist"] })]),
  });

  useEffect(() => {
    if (requestedTab === "plan") {
      setSearchParams({});
      window.setTimeout(() => document.querySelector("#position-plan")?.scrollIntoView({ block: "start" }), 0);
    }
  }, [requestedTab, setSearchParams]);

  if (stock.isLoading) return <StockPageSkeleton />;
  if (stock.isError || !stock.data) return <section className="data-panel p-6"><WarningCircle size={24} className="text-red-700" /><h1 className="mb-0 mt-3 text-xl font-semibold">无法打开个股档案</h1><p className="mb-0 mt-2 text-sm text-slate-600">{stock.error instanceof ApiError ? stock.error.message : "请返回个股档案后重试。"}</p></section>;

  const instrument = stock.data;
  function changeTab(tab: WorkspaceTab) { setSearchParams(tab === "overview" ? {} : { tab }); }

  return <div className="stock-workspace">
    <section className="stock-selector" aria-label="选择股票">
      <div className="flex min-w-0 items-center gap-3">
        <Link to="/tools/stocks" className="icon-button shrink-0" aria-label="返回个股档案"><ArrowLeft size={18} /></Link>
        <div className="min-w-0"><p className="m-0 text-[10px] font-semibold text-slate-500">当前股票</p><p className="m-0 truncate text-sm font-semibold">{instrument.name} <span className="ml-1 font-mono text-[11px] font-normal text-slate-500">{instrument.canonical_code}</span></p></div>
      </div>
      <div className="w-full min-w-0 md:max-w-md"><StockSearch placeholder="输入股票名称或代码，快速切换" /></div>
    </section>

    <header className="stock-identity">
      <div className="min-w-0">
        <div className="flex flex-wrap items-center gap-2"><h1>{instrument.name}</h1>{instrument.is_st && <span className="status-chip status-red">风险警示</span>}<span className="status-chip">{instrument.security_type === "ETF" ? "场内 ETF" : boardLabel[instrument.board]}</span></div>
        <p>{instrument.canonical_code} · {instrument.exchange === "SSE" ? "上海证券交易所" : "深圳证券交易所"} · {snapshot.data?.quote_fallback ? `日线截至 ${snapshot.data.market_date ?? "尚未同步"}` : `iFinD行情 ${snapshot.data?.quote_at ? new Date(snapshot.data.quote_at).toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit" }) : "读取中"}`}</p>
      </div>
      {instrument.watchlist ? <span className="button-secondary pointer-events-none"><Check size={15} weight="bold" />已关注</span> : <button type="button" className="button-primary" disabled={add.isPending} onClick={() => add.mutate()}><Plus size={15} />{add.isPending ? "正在添加" : "加入关注"}</button>}
    </header>

    <nav className="stock-tabs" aria-label="个股档案工作界面">
      {tabs.map(({ key, label, icon: Icon }) => <button key={key} type="button" aria-current={activeTab === key ? "page" : undefined} className={activeTab === key ? "stock-tab stock-tab-active" : "stock-tab"} onClick={() => changeTab(key)}><Icon size={16} />{label}</button>)}
    </nav>

    {activeTab === "overview" && <OverviewTab instrumentId={instrument.id} snapshot={snapshot.data} loading={snapshot.isLoading} valuation={valuation.data} openResearch={(view) => { setResearchView(view); setSearchParams({ tab: "research" }); }} />}
    {activeTab === "timeline" && <MemoryTimeline instrument={instrument} embedded />}
    {activeTab === "research" && <ResearchTab instrumentId={instrument.id} active={researchView} setActive={setResearchView} />}
    {activeTab === "reminders" && <RemindersTab instrumentId={instrument.id} today={today.data} decisions={decisionTasks.data} loading={today.isLoading || decisionTasks.isLoading} error={today.isError || decisionTasks.isError} />}
    {activeTab === "holdings" && <HoldingsTab instrumentId={instrument.id} snapshot={snapshot.data} positions={positions.data ?? []} facts={accountFacts.data} loading={positions.isLoading || accountFacts.isLoading} error={positions.isError || accountFacts.isError} />}
  </div>;
}

function OverviewTab({ instrumentId, snapshot, loading, valuation, openResearch }: { instrumentId: string; snapshot?: Snapshot; loading: boolean; valuation?: Valuation; openResearch: (view: ResearchView) => void }) {
  const pnl = Number(snapshot?.unrealized_pnl ?? 0);
  return <div className="mt-4 space-y-4">
    <section className="stock-metric-grid" aria-label="持仓核心指标">
      <Metric label="最新价格" value={loading ? "读取中" : money(snapshot?.latest_price)} note={snapshot?.quote_fallback ? `最近日线 ${snapshot.market_date ?? "未同步"}` : snapshot?.quote_status === "LIVE" ? "同花顺 iFinD 实时行情" : "同花顺 iFinD 收盘行情"} />
      <Metric label="持仓股数" value={loading ? "读取中" : `${number(snapshot?.quantity)} 股`} note={`可卖 ${number(snapshot?.sellable_quantity)} 股`} />
      <Metric label="持仓市值" value={loading ? "读取中" : money(snapshot?.market_value)} note={snapshot?.account_count ? `${snapshot.account_count} 个账户持有` : "当前未持有"} />
      <Metric label="浮动盈亏" value={loading ? "读取中" : money(snapshot?.unrealized_pnl)} note={`成本 ${money(snapshot?.total_cost)}`} tone={pnl > 0 ? "positive" : pnl < 0 ? "negative" : undefined} />
      <Metric label="持仓收益" value={loading ? "读取中" : percent(snapshot?.holding_return)} note={`均价 ${money(snapshot?.average_cost)}`} tone={pnl > 0 ? "positive" : pnl < 0 ? "negative" : undefined} />
      <Metric label="组合权重" value={loading ? "读取中" : percent(snapshot?.portfolio_weight)} note="按已知收盘市值计算" />
    </section>
    <PositionPlanPanel instrumentId={instrumentId} snapshot={snapshot} valuation={valuation} openValuation={() => openResearch("valuation")} />
  </div>;
}

function emptyLevels(): PositionPlanLevel[] {
  return (["BUY", "SELL"] as const).flatMap((side) => Array.from({ length: 4 }, (_, index) => ({
    id: null,
    side,
    level_no: index + 1,
    price: null,
    quantity: null,
    status: "UNTRIGGERED" as PositionPlanLevelStatus,
    trigger_id: null,
    confirmation_status: null,
  })));
}

function planToForm(plan: PositionPlan): PositionPlanForm {
  return {
    portfolio_role: plan.portfolio_role ?? "",
    target_quantity: plan.target_quantity === "0" ? "" : plan.target_quantity,
    target_weight_percent: plan.target_weight === "0" ? "" : String(Number(plan.target_weight) * 100),
    levels: plan.levels.length === 8 ? plan.levels.map((item) => ({ ...item })) : emptyLevels(),
  };
}

function PositionPlanPanel({ instrumentId, snapshot, valuation, openValuation }: { instrumentId: string; snapshot?: Snapshot; valuation?: Valuation; openValuation: () => void }) {
  const client = useQueryClient();
  const query = useQuery({ queryKey: ["position-plan", instrumentId], queryFn: () => apiRequest<PositionPlan>(`/stocks/${instrumentId}/position-plan`) });
  const [form, setForm] = useState<PositionPlanForm | null>(null);
  const [dirty, setDirty] = useState(false);
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    if (query.data && !dirty) setForm(planToForm(query.data));
  }, [dirty, query.data]);

  const save = useMutation({
    mutationFn: async () => {
      if (!form?.portfolio_role) throw new Error("请选择组合分类");
      const targetQuantity = Number(form.target_quantity || 0);
      const targetWeight = Number(form.target_weight_percent || 0);
      if (!Number.isInteger(targetQuantity) || targetQuantity < 0) throw new Error("目标股数必须是非负整数");
      if (!Number.isFinite(targetWeight) || targetWeight < 0 || targetWeight > 100) throw new Error("目标权重必须在0至100%之间");
      for (const level of form.levels) {
        const hasPrice = level.price != null && level.price !== "";
        const hasQuantity = level.quantity != null && level.quantity !== "";
        if (hasPrice !== hasQuantity) throw new Error(`${level.side === "BUY" ? "B" : "S"}${level.level_no} 的价格和股数必须同时填写`);
        if (hasQuantity && (!Number.isInteger(Number(level.quantity)) || Number(level.quantity) <= 0)) throw new Error(`${level.side === "BUY" ? "B" : "S"}${level.level_no} 的股数必须是正整数`);
        if (hasPrice && Number(level.price) <= 0) throw new Error(`${level.side === "BUY" ? "B" : "S"}${level.level_no} 的价格必须大于0`);
      }
      return apiRequest<PositionPlan>(`/stocks/${instrumentId}/position-plan`, {
        method: "PUT",
        headers: { "If-Match": `"${query.data?.version ?? 0}"`, "Idempotency-Key": crypto.randomUUID() },
        body: JSON.stringify({
          portfolio_role: form.portfolio_role,
          target_quantity: String(targetQuantity),
          target_weight: String(targetWeight / 100),
          levels: form.levels.map((level) => ({ side: level.side, level_no: level.level_no, price: level.price || null, quantity: level.quantity || null, status: level.status })),
        }),
      });
    },
    onSuccess: async (data) => {
      client.setQueryData(["position-plan", instrumentId], data);
      setForm(planToForm(data));
      setDirty(false);
      setSaved(true);
      window.setTimeout(() => setSaved(false), 2500);
      await Promise.all([client.invalidateQueries({ queryKey: ["today"] }), client.invalidateQueries({ queryKey: ["decision-tasks"] }), client.invalidateQueries({ queryKey: ["timeline", instrumentId] })]);
    },
  });

  function updateField<K extends keyof PositionPlanForm>(key: K, value: PositionPlanForm[K]) {
    setForm((current) => current ? { ...current, [key]: value } : current);
    setDirty(true);
    setSaved(false);
  }
  function updateLevel(side: "BUY" | "SELL", levelNo: number, patch: Partial<PositionPlanLevel>) {
    setForm((current) => current ? { ...current, levels: current.levels.map((level) => level.side === side && level.level_no === levelNo ? { ...level, ...patch } : level) } : current);
    setDirty(true);
    setSaved(false);
  }

  const published = valuation?.versions[0];
  const anchor = valuation ? {
    bear: published?.bear_price ?? valuation.bear_price,
    base: published?.base_price ?? valuation.base_price,
    bull: published?.bull_price ?? valuation.bull_price,
    label: published ? `正式版本 v${published.version_no}` : "估值草稿",
  } : null;
  const latest = snapshot?.latest_price == null ? null : Number(snapshot.latest_price);
  const currentRange = !anchor || latest == null ? "数据不足" : latest <= Number(anchor.bear) ? "Bear 以下" : latest <= Number(anchor.base) ? "Bear 至 Base" : latest <= Number(anchor.bull) ? "Base 至 Bull" : "Bull 以上";
  const margin = !anchor || latest == null || Number(anchor.base) === 0 ? null : (Number(anchor.base) - latest) / Number(anchor.base);

  return <section id="position-plan" className="data-panel scroll-mt-24">
    <div className="panel-head position-plan-head">
      <div><h2 className="panel-title">标的定位与持仓计划</h2><p>定位、估值与八个买卖档位统一保存</p></div>
      <div className="position-plan-actions"><span aria-live="polite" className={save.isError ? "save-state error" : "save-state"}>{save.isPending ? "正在保存" : save.isError ? (save.error instanceof ApiError ? save.error.message : save.error.message) : saved ? "已保存" : dirty ? "有未保存修改" : query.data?.version ? `版本 v${query.data.version}` : "尚未保存"}</span><button type="button" className="button-primary" disabled={save.isPending || !dirty} onClick={() => save.mutate()}>{save.isPending ? "保存中" : "保存持仓计划"}</button></div>
    </div>
    {query.isLoading || !form ? <div className="position-plan-skeleton" aria-label="正在读取持仓计划"><div /><div /></div> : query.isError ? <Empty icon={WarningCircle} title="持仓计划暂时不可用" detail="请刷新后重试，现有计划数据不会丢失。" /> : <div className="position-plan-layout">
      <aside className="position-plan-positioning">
        <div className="position-plan-section-title"><Target size={17} weight="duotone" /><div><strong>标的定位</strong><span>组合中的职责与目标</span></div></div>
        <label><span>组合分类</span><select className="field" value={form.portfolio_role} onChange={(event) => updateField("portfolio_role", event.target.value as PortfolioRole)}><option value="" disabled>请选择</option><option value="FORWARD">前锋</option><option value="MIDFIELD">中场</option><option value="DEFENSE">后卫</option></select></label>
        <label><span>目标股数</span><div className="input-suffix"><input className="field" type="number" min="0" step="1" inputMode="numeric" placeholder="0" value={form.target_quantity} onChange={(event) => updateField("target_quantity", event.target.value)} /><em>股</em></div></label>
        <label><span>目标权重</span><div className="input-suffix"><input className="field" type="number" min="0" max="100" step="0.01" inputMode="decimal" placeholder="0.00" value={form.target_weight_percent} onChange={(event) => updateField("target_weight_percent", event.target.value)} /><em>%</em></div></label>
      </aside>
      <div className="position-plan-main">
        <div className="position-plan-valuation-head"><div className="position-plan-section-title"><Coins size={17} weight="duotone" /><div><strong>持仓计划</strong><span>{anchor?.label ?? "尚未建立估值"}</span></div></div><button type="button" onClick={openValuation}>维护三档估值</button></div>
        {anchor ? <><div className="position-plan-valuation"><div><span>Bear</span><strong>{money(anchor.bear)}</strong><TrendDown size={16} /></div><div><span>Base</span><strong>{money(anchor.base)}</strong><Target size={16} /></div><div><span>Bull</span><strong>{money(anchor.bull)}</strong><TrendUp size={16} /></div></div><div className="position-plan-context"><div><span>当前区间</span><strong>{currentRange}</strong></div><div><span>Base 安全边际</span><strong className={margin != null && margin >= 0 ? "text-red-700" : ""}>{margin == null ? "数据不足" : percent(String(margin))}</strong></div><p>{snapshot?.quote_fallback ? `按 ${snapshot.market_date ?? "最近"} 日线计算` : "按同花顺 iFinD 最新行情计算"}</p></div></> : <div className="position-plan-empty-valuation"><span>尚未建立 Bear、Base、Bull 三档估值</span><button type="button" onClick={openValuation}>现在维护</button></div>}
        <div className="position-plan-levels"><LevelEditor side="BUY" levels={form.levels.filter((item) => item.side === "BUY")} update={updateLevel} /><LevelEditor side="SELL" levels={form.levels.filter((item) => item.side === "SELL")} update={updateLevel} /></div>
      </div>
    </div>}
  </section>;
}

function LevelEditor({ side, levels, update }: { side: "BUY" | "SELL"; levels: PositionPlanLevel[]; update: (side: "BUY" | "SELL", levelNo: number, patch: Partial<PositionPlanLevel>) => void }) {
  return <section className={`position-level-group ${side === "SELL" ? "sell" : "buy"}`}><header><div><strong>{side === "BUY" ? "买入档位" : "卖出档位"}</strong><span>{side === "BUY" ? "价格到达计划区间后分档决策" : "按目标价格分档管理退出"}</span></div><span>4 档</span></header><div className="position-level-column-head"><span>档位</span><span>价格</span><span>股数</span><span>状态</span></div>{levels.sort((a, b) => a.level_no - b.level_no).map((level) => <div className="position-level-row" key={`${side}-${level.level_no}`}><strong>{side === "BUY" ? "B" : "S"}{level.level_no}</strong><input aria-label={`${side === "BUY" ? "买入" : "卖出"}${level.level_no}档价格`} type="number" min="0" step="0.01" inputMode="decimal" placeholder="价格" value={level.price ?? ""} onChange={(event) => update(side, level.level_no, { price: event.target.value || null })} /><input aria-label={`${side === "BUY" ? "买入" : "卖出"}${level.level_no}档股数`} type="number" min="0" step="1" inputMode="numeric" placeholder="股数" value={level.quantity ?? ""} onChange={(event) => update(side, level.level_no, { quantity: event.target.value || null })} /><select aria-label={`${side === "BUY" ? "买入" : "卖出"}${level.level_no}档状态`} value={level.status} onChange={(event) => update(side, level.level_no, { status: event.target.value as PositionPlanLevelStatus })}>{(Object.keys(levelStatusLabel) as PositionPlanLevelStatus[]).map((status) => <option key={status} value={status}>{levelStatusLabel[status]}</option>)}</select>{level.confirmation_status === "PROCEED" && <small>投前确认已完成</small>}</div>)}</section>;
}

function ResearchTab({ instrumentId, active, setActive }: { instrumentId: string; active: ResearchView; setActive: (value: ResearchView) => void }) {
  const views: { key: ResearchView; label: string; detail: string }[] = [{ key: "judgment", label: "核心判断", detail: "论点、证据与失效条件" }, { key: "valuation", label: "三档估值", detail: "Bear、Base、Bull" }];
  return <div className="mt-4"><div className="research-switcher">{views.map((item, index) => <button type="button" key={item.key} className={active === item.key ? "active" : ""} onClick={() => setActive(item.key)}><span>{String(index + 1).padStart(2, "0")}</span><strong>{item.label}</strong><small>{item.detail}</small><CaretRight size={15} /></button>)}</div><div className="mt-4">{active === "judgment" ? <JudgmentPanel instrumentId={instrumentId} /> : <ValuationPanel instrumentId={instrumentId} />}</div></div>;
}

function RemindersTab({ instrumentId, today, decisions, loading, error }: { instrumentId: string; today?: TodayOverview; decisions?: TodayData; loading: boolean; error: boolean }) {
  const client = useQueryClient();
  const [creating, setCreating] = useState(false);
  const create = useMutation({ mutationFn: (body: { title: string; detail: string; due_at: string }) => apiRequest("/today/tasks", { method: "POST", headers: { "Idempotency-Key": crypto.randomUUID() }, body: JSON.stringify({ instrument_id: instrumentId, ...body }) }), onSuccess: async () => { setCreating(false); await client.invalidateQueries({ queryKey: ["today"] }); } });
  const manual = [...(today?.must_handle ?? []), ...(today?.today_plan ?? [])].filter((item) => item.instrument_id === instrumentId);
  const reviews = (decisions?.review_tasks ?? []).filter((item) => item.instrument_id === instrumentId);
  const triggers = (decisions?.open_triggers ?? []).filter((item) => item.instrument_id === instrumentId);
  const expiring = (decisions?.expiring_plans ?? []).filter((item) => item.instrument_id === instrumentId);
  const total = manual.length + reviews.length + triggers.length + expiring.length;
  return <div className="mt-4 grid gap-4 xl:grid-cols-[minmax(0,1fr)_320px]">
    <Panel title="股票提醒" meta={<span className="status-chip status-red">{total} 项待处理</span>}>
      {loading ? <TimelineSkeleton /> : error ? <Empty icon={WarningCircle} title="提醒暂时不可用" detail="请稍后刷新重试。" /> : total ? <div className="reminder-list">{triggers.map((item) => <article key={item.id}><BellRinging size={18} className="text-red-700" /><div><h3>行动计划已触发</h3><p>{item.plan_version.action === "BUY" ? "买入" : "卖出"}计划等待行动前确认，确认不代表成交。</p><time>{dateTime(item.triggered_at)}</time></div></article>)}{reviews.map((item) => <article key={item.id}><BookOpenText size={18} /><div><h3>判断到期复核</h3><p>正式判断需要按计划重新检查证据与失效条件。</p><time>{dateTime(item.due_at)}</time></div></article>)}{expiring.map((item) => <article key={item.id}><CalendarBlank size={18} /><div><h3>行动计划即将到期</h3><p>{item.current.rationale || "请决定继续、修订或让计划失效。"}</p><time>{dateTime(item.current.valid_until)}</time></div></article>)}{manual.map((item) => <article key={item.id}><Bell size={18} /><div><h3>{item.title}</h3><p>{item.detail || "手工提醒"}</p><time>{dateTime(item.due_at)}</time></div></article>)}</div> : <Empty icon={SealCheck} title="这只股票暂无待办" detail="判断复核、计划到期、触发确认和手工提醒会集中显示在这里。" />}
    </Panel>
    <Panel title="提醒设置" meta={<button type="button" className="text-xs font-semibold text-red-700" onClick={() => setCreating((value) => !value)}>{creating ? "取消" : "新增提醒"}</button>}>
      {creating ? <ReminderForm pending={create.isPending} error={create.error} submit={(body) => create.mutate(body)} /> : <div className="p-4"><p className="m-0 text-xs leading-5 text-slate-600">为研究、公告跟踪或计划复核设置一个明确日期。提醒只进入任务清单，不会自动交易。</p><button type="button" className="button-primary mt-4 w-full" onClick={() => setCreating(true)}><Plus size={15} />创建手工提醒</button></div>}
    </Panel>
  </div>;
}

function ReminderForm({ pending, error, submit }: { pending: boolean; error: Error | null; submit: (body: { title: string; detail: string; due_at: string }) => void }) {
  function onSubmit(event: FormEvent<HTMLFormElement>) { event.preventDefault(); const form = new FormData(event.currentTarget); submit({ title: String(form.get("title")), detail: String(form.get("detail")), due_at: new Date(String(form.get("due_at"))).toISOString() }); }
  const defaultDate = new Date(Date.now() + 24 * 60 * 60 * 1000); defaultDate.setMinutes(defaultDate.getMinutes() - defaultDate.getTimezoneOffset());
  return <form className="space-y-3 p-4" onSubmit={onSubmit}><label className="block text-xs text-slate-600">提醒事项<input name="title" required maxLength={240} className="field mt-1" placeholder="例如：复核季度业绩" /></label><label className="block text-xs text-slate-600">补充说明<textarea name="detail" className="field mt-1 min-h-20 resize-y" /></label><label className="block text-xs text-slate-600">提醒时间<input name="due_at" type="datetime-local" required defaultValue={defaultDate.toISOString().slice(0, 16)} className="field mt-1" /></label>{error && <p className="m-0 text-xs text-red-700">{error instanceof ApiError ? error.message : "创建失败"}</p>}<button type="submit" disabled={pending} className="button-primary w-full">{pending ? "正在创建" : "保存提醒"}</button></form>;
}

function HoldingsTab({ instrumentId, snapshot, positions, facts, loading, error }: { instrumentId: string; snapshot?: Snapshot; positions: Position[]; facts?: AccountFacts; loading: boolean; error: boolean }) {
  const [view, setView] = useState<FlowView>("positions");
  const accountNames = new Map((facts?.accounts ?? []).map((item) => [item.id, item.name]));
  const trades = (facts?.trades ?? []).filter((item) => item.instrument.id === instrumentId);
  const cash = (facts?.ledger_entries ?? []).filter((item) => item.instrument?.id === instrumentId && item.entry_type !== "TRADE_GROSS");
  return <div className="mt-4 space-y-4">
    <section className="stock-holding-strip"><div><span>持仓数量</span><strong>{number(snapshot?.quantity)} 股</strong></div><div><span>可卖数量</span><strong>{number(snapshot?.sellable_quantity)} 股</strong></div><div><span>平均成本</span><strong>{money(snapshot?.average_cost)}</strong></div><div><span>已实现盈亏</span><strong>{money(snapshot?.realized_pnl)}</strong></div></section>
    <Panel title="账户持仓与事实流水" meta={<Link className="text-xs font-semibold text-red-700" to="/tools/account-facts">打开完整账户事实</Link>}>
      <div className="stock-subtabs"><button type="button" className={view === "positions" ? "active" : ""} onClick={() => setView("positions")}>账户持仓 <span>{positions.length}</span></button><button type="button" className={view === "trades" ? "active" : ""} onClick={() => setView("trades")}>买卖成交 <span>{trades.length}</span></button><button type="button" className={view === "cash" ? "active" : ""} onClick={() => setView("cash")}>分红与税费 <span>{cash.length}</span></button></div>
      {loading ? <TimelineSkeleton /> : error ? <Empty icon={WarningCircle} title="持仓与流水暂时不可用" detail="请稍后刷新重试。" /> : view === "positions" ? positions.length ? <div className="overflow-x-auto"><table className="dense-table"><thead><tr><th>账户</th><th className="text-right">持仓股数</th><th className="text-right">可卖股数</th><th className="text-right">平均成本</th><th className="text-right">持仓成本</th><th className="text-right">已实现盈亏</th></tr></thead><tbody>{positions.map((item) => <tr key={item.id}><td className="font-semibold">{accountNames.get(item.account_id) ?? "人民币账户"}</td><td className="num">{number(item.quantity)}</td><td className="num">{number(item.sellable_quantity)}</td><td className="num">{money(item.average_cost)}</td><td className="num">{money(item.total_cost)}</td><td className="num">{money(item.realized_pnl)}</td></tr>)}</tbody></table></div> : <Empty icon={Wallet} title="当前没有持仓" detail="成交事实入账后，系统会重建数量、成本和可卖股数。" /> : view === "trades" ? trades.length ? <div className="overflow-x-auto"><table className="dense-table"><thead><tr><th>成交时间</th><th>账户</th><th>方向</th><th className="text-right">价格</th><th className="text-right">数量</th><th className="text-right">成交额</th><th className="text-right">费用</th></tr></thead><tbody>{trades.map((item) => <tr key={item.id} className={item.reversed ? "bg-slate-50 text-slate-600 line-through" : ""}><td className="font-mono">{dateTime(item.executed_at)}</td><td>{accountNames.get(item.account_id) ?? "人民币账户"}</td><td><span className={item.side === "BUY" ? "status-chip status-red" : "status-chip"}>{item.side === "BUY" ? "买入" : "卖出"}</span></td><td className="num">{money(item.price, 3)}</td><td className="num">{number(item.quantity)}</td><td className="num">{money(item.gross_amount)}</td><td className="num">{money(item.total_fees)}</td></tr>)}</tbody></table></div> : <Empty icon={Receipt} title="暂无买卖成交" detail="这里只展示真实导入或同步的成交记录。" /> : cash.length ? <div className="overflow-x-auto"><table className="dense-table"><thead><tr><th>发生时间</th><th>账户</th><th>类型</th><th>说明</th><th className="text-right">金额</th></tr></thead><tbody>{cash.map((item) => <tr key={item.id} className={item.reversed ? "bg-slate-50 text-slate-600 line-through" : ""}><td className="font-mono">{dateTime(item.occurred_at)}</td><td>{accountNames.get(item.account_id) ?? "人民币账户"}</td><td>{entryLabel[item.entry_type] ?? item.entry_type}</td><td className="max-w-sm truncate">{item.description}</td><td className={`num ${Number(item.amount) >= 0 ? "text-red-700" : "text-emerald-700"}`}>{money(item.amount)}</td></tr>)}</tbody></table></div> : <Empty icon={Coins} title="暂无分红与税费" detail="佣金、过户费、印花税、其他费用和税后分红会逐笔列出。" />}
    </Panel>
  </div>;
}

function StockPageSkeleton() { return <div className="space-y-4" aria-label="正在读取股票档案"><div className="h-16 animate-pulse rounded-xl bg-white" /><div className="h-24 animate-pulse rounded-xl bg-white" /><div className="grid grid-cols-2 gap-px overflow-hidden rounded-xl bg-slate-200 md:grid-cols-6">{Array.from({ length: 6 }).map((_, index) => <div key={index} className="h-24 animate-pulse bg-white" />)}</div></div>; }
function TimelineSkeleton() { return <div className="space-y-3 p-4">{Array.from({ length: 4 }).map((_, index) => <div key={index} className="h-14 animate-pulse rounded-lg bg-slate-100" />)}</div>; }
