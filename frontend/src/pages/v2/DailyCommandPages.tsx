import {
  ArrowRight,
  CalendarCheck,
  Crosshair,
  Gauge,
  GridFour,
  ShieldWarning,
  WarningCircle,
  X,
} from "@phosphor-icons/react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import * as echarts from "echarts";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router";

import { ApiError, apiRequest } from "../../services/api";

type Position = { instrument_id: string; instrument: { name: string; canonical_code: string }; quantity: string; sellable_quantity: string; average_cost: string; latest_close: string | null; market_date: string | null; quote_at: string | null; quote_status: "LIVE" | "CLOSED" | "STALE" | "MISSING"; quote_fallback: boolean; market_value: string | null; unrealized_pnl: string | null; realized_pnl: string; bear_price: string | null; base_price: string | null; bull_price: string | null; valuation_valid_until: string | null; weight?: string | null; bear_downside?: string | null; risk_contribution?: string | null };
type Performance = { benchmark: { code: string; name: string }; data_status: string; series: { date: string; account_nav: string | null; benchmark_nav: string | null; total_assets: string | null }[]; metrics: { position_value: string | null; available_cash: string; unrealized_pnl: string | null; realized_pnl: string; after_tax_dividend: string } };
type AccountFactsMeta = { status: "VERIFIED" | "PENDING" | "MISMATCH"; as_of: string | null; open_reconciliation_count: number; unverified_trade_count: number };
type WarRoom = { as_of: string; market_as_of: string | null; account_facts: AccountFactsMeta; performance: Performance; portfolio_structure: { role: string; value: string; ratio: string | null }[]; summary: { cash: string; market_value: string; total_assets: string; position_count: number; unknown_price_count: number }; trade_execution: { trigger_id: string; instrument_id: string; name: string; code: string; status: string; observed_price: string | null; triggered_at: string }[]; major_risks: { kind: string; label: string; count: number }[]; near_buy_levels: { instrument_id: string; name: string; code: string; level: string; target_price: string; latest_price: string | null; distance: string | null }[]; positions: Position[] };
type Risk = { as_of: string; market_as_of: string | null; account_facts: AccountFactsMeta; quantitative: { status: string; engine?: string; sample_days: number; required_days: number; annualized_volatility?: string; cvar_95_daily?: string; maximum_drawdown?: string; risk_contributions?: { instrument_id: string; contribution: string }[] }; metrics: Record<string, string | number | null>; limits: Record<string, string | number | null>; positions: Position[] };
type CorrelationInstrument = { id: string; name: string; canonical_code: string };
type CorrelationPair = { left_instrument_id: string; right_instrument_id: string; correlation: string };
type Correlation = { status: "COMPLETE" | "PARTIAL" | "INSUFFICIENT_DATA" | "ENGINE_UNAVAILABLE"; requested_days: number; sample_days: number; minimum_days: number; date_start: string | null; date_end: string | null; instrument_ids: string[]; instruments: CorrelationInstrument[]; matrix: (string | null)[][]; pairs: CorrelationPair[] };
type ReviewPlan = { id: string; instrument_id: string; instrument: { name: string; canonical_code: string }; due_at: string; overdue: boolean; judgment_version: number; thesis: string; invalidation_conditions: string };
type Today = { as_of: string; review_plan: ReviewPlan[]; must_handle: unknown[]; today_plan: unknown[]; backlog_count: number; system_counts: { expired_plans: number; unconfirmed_triggers: number } };
type ProcessItem = { status: string; reason: string | null };
type MarketEvidence = { status: string; stock_return?: string | null; excess_return?: string | null };
type ExecutionCheck = { trade_id: string; instrument_id: string; instrument: { name: string; canonical_code: string }; trade_date: string; side: string; price: string; quantity: string; horizon: number; target_date: string | null; due: boolean; status: string; version: number; conclusion: string; discipline_note: string; next_improvement: string; process_evidence: { judgment: ProcessItem; valuation: ProcessItem; plan: ProcessItem; confirmation: ProcessItem; execution_consistency: ProcessItem }; market_evidence: MarketEvidence };
type ReviewDay = { as_of: string; overview: { due_judgment_reviews: number; open_confirmations: number; due_execution_checks: number; completed_execution_checks: number; unplanned_trades: number; unverified_trades: number; reconciliation_issues: number }; account_facts: AccountFactsMeta; execution_checks: ExecutionCheck[] };

const roleLabel: Record<string, string> = { FORWARD: "前锋", MIDFIELD: "中场", DEFENSE: "后卫", UNCLASSIFIED: "未定位", CASH: "现金" };
const roleColor: Record<string, string> = { FORWARD: "#a33a36", MIDFIELD: "#c7836f", DEFENSE: "#6f7b86", UNCLASSIFIED: "#a8a09b", CASH: "#d8c9b5" };
const chartColor = { text: "#514640", muted: "#6a5c55", line: "#ded5cf", softLine: "#eee7e3", paper: "#fffdf9" };
const money = (value: string | null | undefined) => value == null ? "数据不足" : new Intl.NumberFormat("zh-CN", { style: "currency", currency: "CNY", maximumFractionDigits: 2 }).format(Number(value));
const percent = (value: string | null | undefined, digits = 1) => value == null ? "数据不足" : `${(Number(value) * 100).toFixed(digits)}%`;
const dateTime = (value: string | null | undefined) => value ? new Date(value).toLocaleString("zh-CN", { month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" }) : "尚无记录";
const factsLabel = (value: AccountFactsMeta["status"]) => value === "VERIFIED" ? "账户已核对" : value === "MISMATCH" ? "账户有差异" : "账户待核对";
const reviewEvidence = (item: ExecutionCheck) => {
  const evidence = item.market_evidence;
  if (!evidence || evidence.status === "PENDING") return "结果待观察";
  if (evidence.status !== "COMPLETE") return "行情缺失";
  return `${item.horizon}D ${percent(evidence.stock_return)} / 超额 ${percent(evidence.excess_return)}`;
};

function Chart({ option, label }: { option: echarts.EChartsOption; label: string }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!ref.current) return;
    const chart = echarts.init(ref.current, undefined, { renderer: "canvas" });
    chart.setOption(option);
    const resize = () => chart.resize();
    window.addEventListener("resize", resize);
    return () => { window.removeEventListener("resize", resize); chart.dispose(); };
  }, [option]);
  return <div ref={ref} className="command-chart" role="img" aria-label={label} />;
}

function State({ loading, error, retry, children }: { loading: boolean; error: boolean; retry: () => void; children: React.ReactNode }) {
  if (loading) return <div className="command-skeleton"><span /><span /><span /><span /></div>;
  if (error) return <div className="command-error"><WarningCircle size={25} /><p>数据暂时无法读取。</p><button className="button-secondary" type="button" onClick={retry}>重新加载</button></div>;
  return <>{children}</>;
}

function Head({ title, subtitle }: { title: string; subtitle: string }) {
  return <header className="command-page-head"><div><h1>{title}</h1><p>{subtitle}</p></div><time>{new Date().toLocaleDateString("zh-CN", { month: "2-digit", day: "2-digit", weekday: "short" })}</time></header>;
}

export function WarRoomPage() {
  const query = useQuery({ queryKey: ["war-room"], queryFn: () => apiRequest<WarRoom>("/war-room") });
  const data = query.data;
  const navOption: echarts.EChartsOption = {
    animationDuration: 250,
    grid: { left: 14, right: 20, top: 58, bottom: 18, containLabel: true },
    tooltip: {
      trigger: "axis",
      backgroundColor: chartColor.paper,
      borderColor: chartColor.line,
      borderWidth: 1,
      textStyle: { color: chartColor.text, fontSize: 11 },
      axisPointer: { lineStyle: { color: "#b9aaa2", type: "dashed" } },
    },
    legend: {
      top: 12,
      left: 14,
      itemWidth: 20,
      itemHeight: 3,
      itemGap: 22,
      padding: [6, 8],
      backgroundColor: "rgba(255, 253, 249, 0.94)",
      borderColor: chartColor.line,
      borderWidth: 1,
      borderRadius: 6,
      textStyle: { color: chartColor.text, fontSize: 11, fontWeight: 600 },
      data: ["真实账户净值", "中证500"],
    },
    xAxis: {
      type: "category",
      boundaryGap: false,
      data: data?.performance.series.map((item) => item.date.slice(5)) ?? [],
      axisLine: { lineStyle: { color: chartColor.line } },
      axisTick: { show: false },
      axisLabel: { color: chartColor.muted, fontSize: 10, hideOverlap: true, margin: 10 },
    },
    yAxis: {
      type: "value",
      scale: true,
      axisLine: { show: false },
      axisTick: { show: false },
      axisLabel: { color: chartColor.muted, formatter: (value: number) => value.toFixed(2), fontSize: 10, margin: 10 },
      splitLine: { lineStyle: { color: chartColor.softLine } },
    },
    series: [
      { name: "真实账户净值", type: "line", showSymbol: false, connectNulls: false, data: data?.performance.series.map((item) => item.account_nav ? Number(item.account_nav) : null) ?? [], lineStyle: { color: "#a13734", width: 2.2 }, itemStyle: { color: "#a13734" }, emphasis: { focus: "series" } },
      { name: "中证500", type: "line", showSymbol: false, connectNulls: false, data: data?.performance.series.map((item) => item.benchmark_nav ? Number(item.benchmark_nav) : null) ?? [], lineStyle: { color: "#66727c", width: 1.8 }, itemStyle: { color: "#66727c" }, emphasis: { focus: "series" } },
    ],
  };
  const structureOption: echarts.EChartsOption = { animationDuration: 250, tooltip: { trigger: "item", formatter: "{b}: {d}%", backgroundColor: chartColor.paper, borderColor: chartColor.line, textStyle: { color: chartColor.text, fontSize: 11 } }, legend: { bottom: 7, itemWidth: 10, itemHeight: 10, itemGap: 13, textStyle: { color: chartColor.text, fontSize: 10 } }, series: [{ type: "pie", radius: ["43%", "67%"], center: ["50%", "41%"], label: { show: false }, data: data?.portfolio_structure.filter((item) => Number(item.value) > 0).map((item) => ({ name: roleLabel[item.role], value: Number(item.value), itemStyle: { color: roleColor[item.role] } })) ?? [] }] };
  return <div className="command-page"><Head title="作战室" subtitle="账户结果、执行动作、风险和估值在同一张作战图上。" /><State loading={query.isLoading} error={query.isError} retry={() => query.refetch()}>{data && <>
    <section className="risk-engine-strip facts-freshness-strip"><div><Gauge size={22} /><span>盘中估值行情</span><strong>{dateTime(data.market_as_of)}</strong></div><div><CalendarCheck size={22} /><span>{factsLabel(data.account_facts.status)}</span><strong>{dateTime(data.account_facts.as_of)}</strong></div><p>{data.account_facts.unverified_trade_count ? `${data.account_facts.unverified_trade_count} 笔手工成交待核对` : "实时价格不等于实时持仓"}</p><div className="facts-quick-actions"><Link to="/tools/account-facts?action=trade">录入成交</Link><Link to="/tools/account-facts?action=verify">核对账户</Link></div></section>
    <div className="war-top-grid"><section className="command-panel war-account"><header><div><span>账户总览</span><h2>投资以来净值</h2></div><small>{data.performance.data_status === "COMPLETE" ? "账户事实已完整重建" : "缺失行情的日期保留空白"}</small></header><Chart option={navOption} label="真实账户净值与中证500对比" /><div className="war-account-metrics">{[["持仓市值", data.performance.metrics.position_value], ["可用现金", data.performance.metrics.available_cash], ["浮动盈亏", data.performance.metrics.unrealized_pnl], ["已实现盈亏", data.performance.metrics.realized_pnl], ["税后分红", data.performance.metrics.after_tax_dividend]].map(([label, value]) => <div key={label}><span>{label}</span><strong>{money(value)}</strong></div>)}</div></section><section className="command-panel war-structure"><header><div><span>组合结构</span><h2>攻守与现金</h2></div><Link to="/tools/stocks">管理定位</Link></header><Chart option={structureOption} label="前锋中场后卫现金组合结构" /></section></div>
    <section className="command-panel war-execution"><header><div><span>交易执行</span><h2>触发与投前确认</h2></div><Link to="/today">进入今日计划</Link></header>{data.trade_execution.length ? <div className="command-table"><div className="command-table-head"><span>股票</span><span>触发价格</span><span>状态</span><span>时间</span><span /></div>{data.trade_execution.map((item) => <div className="command-table-row" key={item.trigger_id}><strong>{item.name}<small>{item.code}</small></strong><span>{item.observed_price ?? "手工触发"}</span><span>{item.status === "OPEN" ? "待确认" : item.status === "PROCEED" ? "继续行动" : item.status === "SKIP" ? "已跳过" : item.status}</span><time>{new Date(item.triggered_at).toLocaleDateString("zh-CN")}</time><Link to={`/tools/stocks/${item.instrument_id}?tab=reminders`}><ArrowRight size={15} /></Link></div>)}</div> : <div className="command-empty">当前没有待执行的计划触发</div>}</section>
    <div className="war-middle-grid"><section className="command-panel"><header><div><span>重大风险</span><h2>需要先处理的缺口</h2></div><Link to="/risk">风险详情</Link></header><div className="war-risk-list">{data.major_risks.map((item) => <div key={item.kind}><ShieldWarning size={18} /><span>{item.label}</span><strong className={item.count ? "danger" : ""}>{item.count}</strong></div>)}</div></section><section className="command-panel"><header><div><span>接近买入</span><h2>距买入档位15%以内</h2></div><Link to="/tools/opportunities">机会池</Link></header>{data.near_buy_levels.length ? <div className="near-buy-list">{data.near_buy_levels.map((item) => <Link to={`/tools/stocks/${item.instrument_id}`} key={`${item.instrument_id}-${item.level}`}><strong>{item.name}<small>{item.level}</small></strong><span>目标 {item.target_price}</span><em>{item.distance == null ? "行情缺失" : `距离 ${percent(item.distance)}`}</em></Link>)}</div> : <div className="command-empty">暂无接近买入档位的股票</div>}</section></div>
    <section className="command-panel war-holdings"><header><div><span>当前持仓与估值</span><h2>{data.summary.position_count} 只持仓</h2></div><Link to="/tools/account-facts">账户事实</Link></header>{data.positions.length ? <div className="command-holdings-scroll"><table><thead><tr><th>股票</th><th>数量</th><th>成本</th><th>最新价</th><th>市值</th><th>浮动盈亏</th><th>Bear</th><th>Base</th><th>Bull</th></tr></thead><tbody>{data.positions.map((item) => <tr key={item.instrument_id}><td><Link to={`/tools/stocks/${item.instrument_id}`}>{item.instrument.name}<small>{item.instrument.canonical_code}</small></Link></td><td>{item.quantity}</td><td>{item.average_cost}</td><td>{item.latest_close ?? "缺失"}<small>{item.quote_fallback ? "日线收盘" : item.quote_status === "LIVE" ? "实时" : "收盘"}</small></td><td>{money(item.market_value)}</td><td className={Number(item.unrealized_pnl) >= 0 ? "positive" : "negative"}>{money(item.unrealized_pnl)}</td><td>{item.bear_price ?? "未发布"}</td><td>{item.base_price ?? "未发布"}</td><td>{item.bull_price ?? "未发布"}</td></tr>)}</tbody></table></div> : <div className="command-empty">暂无持仓事实</div>}</section>
  </>}</State></div>;
}

export function RiskPage() {
  const query = useQuery({ queryKey: ["risk"], queryFn: () => apiRequest<Risk>("/risk") });
  const data = query.data;
  const contribution = data?.positions.filter((item) => item.risk_contribution != null) ?? [];
  const contributionOption: echarts.EChartsOption = { grid: { left: 18, right: 24, top: 16, bottom: 20, containLabel: true }, xAxis: { type: "value", axisLine: { lineStyle: { color: chartColor.line } }, axisTick: { show: false }, axisLabel: { color: chartColor.muted, fontSize: 10, formatter: (value: number) => `${value}%` }, splitLine: { lineStyle: { color: chartColor.softLine } } }, yAxis: { type: "category", data: contribution.map((item) => item.instrument.name), axisLine: { show: false }, axisTick: { show: false }, axisLabel: { color: chartColor.text, fontSize: 10, margin: 10 } }, series: [{ type: "bar", data: contribution.map((item) => Number(item.risk_contribution) * 100), itemStyle: { color: "#a13a36", borderRadius: [0, 4, 4, 0] }, barMaxWidth: 18 }] };
  return <div className="command-page"><Head title="风险" subtitle="当前仓位与估值下行使用最新行情；历史波动和回撤继续使用正式日线。" /><State loading={query.isLoading} error={query.isError} retry={() => query.refetch()}>{data && <><section className="risk-engine-strip"><div><Gauge size={22} /><span>风险引擎</span><strong>{data.quantitative.engine ?? "Riskfolio-Lib 7.3.0"}</strong></div><p>{data.quantitative.status === "COMPLETE" ? `${data.quantitative.sample_days} 个共同交易日样本` : `至少需要${data.quantitative.required_days}个共同交易日，当前${data.quantitative.sample_days}个`}</p></section><section className={`account-facts-warning ${data.account_facts.status.toLowerCase()}`}><strong>{factsLabel(data.account_facts.status)}</strong><span>最后核对 {dateTime(data.account_facts.as_of)} · 行情 {dateTime(data.market_as_of)}</span><p>{data.account_facts.status === "VERIFIED" ? "风险估算基于已核对持仓。" : "计算结果保留，但持仓事实尚未确认，不能视为实时准确风险。"}</p><Link to="/tools/account-facts?action=verify">去核对</Link></section><div className="risk-metric-row">{[["年化波动", data.quantitative.annualized_volatility], ["95%日度CVaR", data.quantitative.cvar_95_daily], ["最大回撤", data.quantitative.maximum_drawdown], ["现金比例", data.metrics.cash_ratio as string | null], ["最大单股", data.metrics.largest_position_ratio as string | null]].map(([label, value]) => <div key={label}><span>{label}</span><strong>{percent(value)}</strong></div>)}</div><div className="risk-analysis-grid"><section className="command-panel"><header><div><span>风险贡献</span><h2>谁在主导组合波动</h2></div></header>{data.quantitative.status === "COMPLETE" ? <Chart option={contributionOption} label="各持仓风险贡献" /> : <div className="command-empty">行情样本不足时不生成风险贡献</div>}</section><section className="command-panel"><header><div><span>硬约束</span><h2>A股账户风险缺口</h2></div></header><div className="risk-alert-grid">{[["T+1不可卖", data.metrics.t1_locked_quantity], ["行情过期", data.metrics.stale_price_count], ["估值过期", data.metrics.stale_valuation_count], ["无计划成交", data.metrics.unplanned_trade_count], ["对账差异", data.metrics.reconciliation_issue_count]].map(([label, value]) => <div key={label}><span>{label}</span><strong>{String(value)}</strong></div>)}</div></section></div><CorrelationPanel /><section className="command-panel"><header><div><span>持仓风险明细</span><h2>估值下行与风险贡献</h2></div><Link to="/settings/profile">设置阈值</Link></header><div className="command-holdings-scroll"><table><thead><tr><th>股票</th><th>组合权重</th><th>风险贡献</th><th>Bear下行</th><th>T+1可卖</th><th>行情状态</th></tr></thead><tbody>{data.positions.map((item) => <tr key={item.instrument_id}><td><Link to={`/tools/stocks/${item.instrument_id}`}>{item.instrument.name}<small>{item.instrument.canonical_code}</small></Link></td><td>{percent(item.weight)}</td><td>{percent(item.risk_contribution)}</td><td className={Number(item.bear_downside) < 0 ? "negative" : ""}>{percent(item.bear_downside)}</td><td>{item.sellable_quantity} / {item.quantity}</td><td>{item.quote_fallback ? `日线 ${item.market_date ?? "缺失"}` : `${item.quote_status === "LIVE" ? "实时" : "收盘"} ${dateTime(item.quote_at)}`}</td></tr>)}</tbody></table></div></section></>}</State></div>;
}

export function CorrelationPanel() {
  const [windowDays, setWindowDays] = useState<60 | 120 | 250>(120);
  const [selected, setSelected] = useState<CorrelationPair | null>(null);
  const query = useQuery({
    queryKey: ["risk-correlation", windowDays],
    queryFn: () => apiRequest<Correlation>(`/risk/correlation?window_days=${windowDays}`),
    staleTime: 15 * 60_000,
    placeholderData: (previous) => previous,
  });
  const data = query.data;
  const names = new Map(data?.instruments.map((item) => [item.id, item]) ?? []);
  const selectedPair = selected && data?.pairs.find((item) => item.left_instrument_id === selected.left_instrument_id && item.right_instrument_id === selected.right_instrument_id) ? selected : data?.pairs[0] ?? null;
  const cellStyle = (raw: string | null): React.CSSProperties => {
    if (raw == null) return {};
    const value = Number(raw);
    const strength = Math.abs(value);
    const lightness = Math.max(38, 96 - strength * 58);
    return { backgroundColor: value >= 0 ? `hsl(3 47% ${lightness}%)` : `hsl(153 35% ${lightness}%)`, color: strength >= 0.78 ? "#fffdf9" : "#382f2c" };
  };
  return <section className="command-panel risk-correlation-panel"><header><div><span>持仓相关性</span><h2>日收益率共同变化</h2></div><div className="correlation-window-switch" role="group" aria-label="相关性统计周期">{([60, 120, 250] as const).map((days) => <button type="button" key={days} aria-pressed={windowDays === days} onClick={() => { setWindowDays(days); setSelected(null); }}>{days}日</button>)}</div></header>{query.isLoading && !data ? <div className="correlation-skeleton" aria-label="正在计算持仓相关性"><span /><span /><span /><span /></div> : query.isError ? <div className="correlation-error"><WarningCircle size={20} /><span>相关性暂时无法计算。</span><button type="button" onClick={() => query.refetch()}>重新计算</button></div> : data && data.status === "INSUFFICIENT_DATA" ? <div className="command-empty"><GridFour size={24} /><p>{data.instruments.length < 2 ? "至少需要两只持仓股票才能计算相关性。" : `共同日线只有 ${data.sample_days} 日，至少需要 ${data.minimum_days} 日。`}</p></div> : data && data.matrix.length ? <><div className="correlation-meta"><strong>{data.status === "COMPLETE" ? `${data.sample_days} 个共同交易日` : `当前只有 ${data.sample_days} 个共同交易日`}</strong><span>{data.date_start} 至 {data.date_end}</span><p>红色表示同向，绿色表示反向，颜色越深表示绝对相关性越高。</p>{query.isFetching && <em>更新中</em>}</div><div className="correlation-layout"><div className="correlation-matrix-scroll"><table className="correlation-matrix"><thead><tr><th aria-label="股票" />{data.instruments.map((item) => <th key={item.id} title={`${item.name} ${item.canonical_code}`}>{item.name}</th>)}</tr></thead><tbody>{data.instruments.map((left, rowIndex) => <tr key={left.id}><th title={left.canonical_code}>{left.name}</th>{data.instruments.map((right, columnIndex) => { const raw = data.matrix[rowIndex]?.[columnIndex] ?? null; const pair = rowIndex < columnIndex ? data.pairs.find((item) => item.left_instrument_id === left.id && item.right_instrument_id === right.id) : data.pairs.find((item) => item.left_instrument_id === right.id && item.right_instrument_id === left.id); return <td key={right.id} style={cellStyle(raw)} className={rowIndex === columnIndex ? "diagonal" : ""}>{rowIndex === columnIndex ? <span>1.00</span> : <button type="button" title={`${left.name}与${right.name}：${raw ? Number(raw).toFixed(2) : "数据不足"}`} onClick={() => pair && setSelected(pair)}>{raw == null ? "缺失" : Number(raw).toFixed(2)}</button>}</td>; })}</tr>)}</tbody></table></div><aside className="correlation-pair-panel"><div><span>绝对相关性排序</span><strong>持仓组合</strong></div>{data.pairs.slice(0, 6).map((pair) => <button type="button" className={selectedPair?.left_instrument_id === pair.left_instrument_id && selectedPair?.right_instrument_id === pair.right_instrument_id ? "selected" : ""} key={`${pair.left_instrument_id}-${pair.right_instrument_id}`} onClick={() => setSelected(pair)}><span>{names.get(pair.left_instrument_id)?.name} / {names.get(pair.right_instrument_id)?.name}</span><strong className={Number(pair.correlation) >= 0 ? "positive" : "negative"}>{Number(pair.correlation).toFixed(2)}</strong></button>)}</aside></div>{selectedPair && <div className="correlation-selection" aria-live="polite"><span>当前组合</span><strong>{names.get(selectedPair.left_instrument_id)?.name} 与 {names.get(selectedPair.right_instrument_id)?.name}</strong><em className={Number(selectedPair.correlation) >= 0 ? "positive" : "negative"}>{Number(selectedPair.correlation).toFixed(3)}</em><p>基于 {data.sample_days} 个共同交易日的日收益率，只描述历史共同变化，不代表因果关系。</p></div>}</> : null}</section>;
}

export function TodayPage() {
  const query = useQuery({ queryKey: ["today-v2"], queryFn: () => apiRequest<Today>("/today") });
  const data = query.data;
  return <div className="command-page"><Head title="今日" subtitle="今天只处理到期复核、行动确认和必须处理的账户异常。" /><State loading={query.isLoading} error={query.isError} retry={() => query.refetch()}>{data && <><section className="today-summary"><div><CalendarCheck size={21} /><span>到期复核</span><strong>{data.review_plan.filter((item) => item.overdue).length}</strong></div><div><Crosshair size={21} /><span>待确认触发</span><strong>{data.system_counts.unconfirmed_triggers}</strong></div><div><WarningCircle size={21} /><span>过期计划</span><strong>{data.system_counts.expired_plans}</strong></div></section><section className="command-panel today-review-plan"><header><div><span>今日复核计划</span><h2>到期判断与未来7天安排</h2></div><small>发布新版正式判断后，系统自动安排下一次复核</small></header>{data.review_plan.length ? <div>{data.review_plan.map((item) => <article key={item.id} className={item.overdue ? "overdue" : ""}><time>{new Date(item.due_at).toLocaleDateString("zh-CN")}</time><div><h3>{item.instrument.name}<small>{item.instrument.canonical_code}  正式判断 v{item.judgment_version}</small></h3><p>{item.thesis}</p><dl><dt>需要验证</dt><dd>{item.invalidation_conditions}</dd></dl></div><div className="today-plan-actions"><Link to={`/tools/stocks/${item.instrument_id}?tab=research`}>开始复核</Link></div></article>)}</div> : <div className="command-empty">今天和未来7天没有到期判断，系统不会编造任务。</div>}</section></>}</State></div>;
}

export function OperatingReviewPage() {
  const client = useQueryClient();
  const query = useQuery({ queryKey: ["review-day"], queryFn: () => apiRequest<ReviewDay>("/review-day") });
  const [editing, setEditing] = useState<ExecutionCheck | null>(null);
  const data = query.data;
  return <div className="command-page"><Head title="复盘" subtitle="先看复核日全貌，再按每笔已执行计划完成30、60、90个交易日核对。" /><State loading={query.isLoading} error={query.isError} retry={() => query.refetch()}>{data && <><section className="review-day-overview"><div><span>到期判断复核</span><strong>{data.overview.due_judgment_reviews}</strong></div><div><span>待投前确认</span><strong>{data.overview.open_confirmations}</strong></div><div><span>到期执行核对</span><strong>{data.overview.due_execution_checks}</strong></div><div><span>已完成核对</span><strong>{data.overview.completed_execution_checks}</strong></div><div><span>无计划成交</span><strong>{data.overview.unplanned_trades}</strong></div><div><span>未核对成交</span><strong>{data.overview.unverified_trades}</strong></div><div><span>账户差异</span><strong>{data.overview.reconciliation_issues}</strong></div></section><section className="command-panel review-execution"><header><div><span>执行核对</span><h2>交易计划30 / 60 / 90个交易日复盘</h2></div><Link to="/tools/trade-reviews">查看逐笔结果证据</Link></header>{data.execution_checks.length ? <div className="review-check-list">{data.execution_checks.map((item) => <article key={`${item.trade_id}-${item.horizon}`} className={`${item.due ? "due" : "future"} ${item.status === "COMPLETED" ? "completed" : ""}`}><div className="review-check-stock"><strong>{item.instrument.name}</strong><small>{item.instrument.canonical_code}</small><span>{item.side === "BUY" ? "买入" : "卖出"} {item.trade_date}</span></div><div className="review-check-horizon"><strong>{item.horizon}D</strong><span>{item.target_date ?? "交易日历待补齐"}</span><em>{reviewEvidence(item)}</em></div><div className="review-process-flags">{[["判断", item.process_evidence.judgment], ["估值", item.process_evidence.valuation], ["计划", item.process_evidence.plan], ["确认", item.process_evidence.confirmation], ["一致", item.process_evidence.execution_consistency]].map(([label, evidence]) => <span className={(evidence as ProcessItem).status === "PRESENT" || (evidence as ProcessItem).status === "PASS" ? "pass" : "miss"} key={label as string}>{label as string}</span>)}</div><div className="review-check-action">{item.status === "COMPLETED" ? <button type="button" onClick={() => setEditing(item)}>查看复盘</button> : item.due ? <button type="button" onClick={() => setEditing(item)}>完成复盘</button> : <span>{item.target_date ? "尚未到期" : "日历不足"}</span>}</div></article>)}</div> : <div className="command-empty">暂无可核对的真实成交</div>}</section></>}</State>{editing && <ExecutionReviewDialog item={editing} close={() => setEditing(null)} saved={async () => { setEditing(null); await client.invalidateQueries({ queryKey: ["review-day"] }); }} />}</div>;
}

function ExecutionReviewDialog({ item, close, saved }: { item: ExecutionCheck; close: () => void; saved: () => Promise<void> }) {
  const [draft, setDraft] = useState({ conclusion: item.conclusion, discipline_note: item.discipline_note, next_improvement: item.next_improvement });
  const mutation = useMutation({ mutationFn: () => apiRequest(`/review-day/executions/${item.trade_id}/${item.horizon}`, { method: "PUT", headers: { "Idempotency-Key": crypto.randomUUID() }, body: JSON.stringify({ ...draft, version: item.version }) }), onSuccess: saved });
  return <div className="memory-dialog-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) close(); }}><section className="memory-dialog execution-review-dialog" role="dialog" aria-modal="true" aria-labelledby="execution-review-title"><header><div><h2 id="execution-review-title">{item.instrument.name} {item.horizon}天复盘</h2><p>{item.side === "BUY" ? "买入" : "卖出"} {item.quantity}股，成交价 {item.price}</p></div><button type="button" className="icon-button" aria-label="关闭" onClick={close}><X size={17} /></button></header><div className="execution-review-form"><label><span>结果结论</span><textarea className="field" value={draft.conclusion} onChange={(event) => setDraft((value) => ({ ...value, conclusion: event.target.value }))} placeholder="这笔计划到当前周期的客观结果是什么？" /></label><label><span>纪律核对</span><textarea className="field" value={draft.discipline_note} onChange={(event) => setDraft((value) => ({ ...value, discipline_note: event.target.value }))} placeholder="计划、确认和实际执行是否一致？" /></label><label><span>下一次改进</span><textarea className="field" value={draft.next_improvement} onChange={(event) => setDraft((value) => ({ ...value, next_improvement: event.target.value }))} placeholder="下一次遇到类似场景要如何处理？" /></label></div>{mutation.isError && <p className="form-error">{mutation.error instanceof ApiError ? mutation.error.message : "保存失败，内容仍保留。"}</p>}<footer><Link className="button-secondary" to={`/tools/stocks/${item.instrument_id}`}>打开个股档案</Link><button type="button" className="button-primary" disabled={!item.due || !draft.conclusion.trim() || mutation.isPending} onClick={() => mutation.mutate()}>{mutation.isPending ? "保存中" : "保存复盘"}</button></footer></section></div>;
}
