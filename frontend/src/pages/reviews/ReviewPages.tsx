import {
  ArrowClockwise,
  ChartLine,
  Funnel,
  LinkSimple,
  Tag,
  WarningCircle,
  X,
} from "@phosphor-icons/react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";

import { ApiError, apiRequest } from "../../services/api";
import type {
  HorizonResult,
  TradeEvidence,
  TradeResult,
  TradeResultList,
  TradeResultSummary,
} from "../../types/reviews";

const percent = new Intl.NumberFormat("zh-CN", {
  style: "percent",
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

function metric(value: string | null) {
  if (value == null) return null;
  return percent.format(Number(value));
}

function MetricValue({ result, field = "stock_return" }: { result: HorizonResult; field?: "stock_return" | "excess_return" }) {
  if (result.status === "PENDING") return <span className="trade-state">待观察</span>;
  if (result.status === "MISSING") return <span className="trade-state missing">行情缺失</span>;
  const value = metric(result[field]);
  return <span className={`trade-number ${Number(result[field]) > 0 ? "rise" : Number(result[field]) < 0 ? "fall" : ""}`}>{value}</span>;
}

function PathValue({ trade }: { trade: TradeResult }) {
  if (trade.reversed) return <span className="trade-state">已冲正</span>;
  if (trade.side === "BUY") {
    if (!trade.buy_drawdown || trade.buy_drawdown.status === "MISSING") return <span className="trade-state missing">行情缺失</span>;
    return <span className="trade-path"><strong className={Number(trade.buy_drawdown.drawdown) < 0 ? "fall" : ""}>{metric(trade.buy_drawdown.drawdown)}</strong><small>{trade.buy_drawdown.low_date ?? `${trade.buy_drawdown.observed_days}日观察`}</small></span>;
  }
  if (!trade.sell_path || trade.sell_path.status === "MISSING") return <span className="trade-state missing">行情缺失</span>;
  return <span className="trade-path"><strong><b className="rise">{metric(trade.sell_path.max_rise)}</b> / <b className="fall">{metric(trade.sell_path.max_decline)}</b></strong><small>{trade.sell_path.observed_days}个交易日</small></span>;
}

function RatioValue({ value }: { value: { numerator: number; denominator: number; ratio: string | null } }) {
  return <><strong>{value.ratio == null ? "数据不足" : metric(value.ratio)}</strong><small>{value.denominator ? `${value.numerator} / ${value.denominator}` : "无可用样本"}</small></>;
}

function DecisionSummary({ params, windowDays, setWindowDays, custom }: { params: URLSearchParams; windowDays: 30 | 90; setWindowDays: (value: 30 | 90) => void; custom: boolean }) {
  const summaryParams = new URLSearchParams(params);
  summaryParams.delete("include_reversed");
  summaryParams.delete("limit");
  summaryParams.set("window_days", String(windowDays));
  const query = useQuery({ queryKey: ["trade-results-summary", summaryParams.toString()], queryFn: () => apiRequest<TradeResultSummary>(`/trade-results/summary?${summaryParams}`) });
  const data = query.data;
  return <section id="decision-summary" className="decision-summary" aria-labelledby="decision-summary-title">
    <header><div><p>决策表现总结</p><h2 id="decision-summary-title">结果表现与过程纪律</h2></div><div className="summary-window" aria-label="统计周期"><button className={!custom && windowDays === 30 ? "active" : ""} disabled={custom} onClick={() => setWindowDays(30)}>近30天</button><button className={!custom && windowDays === 90 ? "active" : ""} disabled={custom} onClick={() => setWindowDays(90)}>近90天</button>{custom && <span>自定义周期</span>}</div></header>
    {query.isLoading && <div className="summary-skeleton"><span /><span /><span /><span /></div>}
    {query.isError && <div className="summary-error"><span>总结暂时无法读取，不影响下方逐笔成交。</span><button className="button-secondary" onClick={() => query.refetch()}>重新加载</button></div>}
    {data && <><div className="summary-groups"><section><h3>结果表现</h3><div className="summary-metrics"><div><span>成交数量</span><strong>{data.trade_count}</strong><small>{data.period.date_from} 至 {data.period.date_to}</small></div><div><span>20D跑赢中证500</span><RatioValue value={data.result_metrics.outperformed_20d} /></div><div><span>平均买后最大回撤</span><strong>{metric(data.result_metrics.average_buy_drawdown.value) ?? "数据不足"}</strong><small>{data.result_metrics.average_buy_drawdown.sample_count ? `${data.result_metrics.average_buy_drawdown.sample_count}笔买入` : "无可用样本"}</small></div><div><span>卖出后继续上涨</span><RatioValue value={data.result_metrics.sell_continued_rise} /></div></div></section><section><h3>过程纪律</h3><div className="summary-metrics process"><div><span>计划关联率</span><RatioValue value={data.process_metrics.plan_linked} /></div><div><span>投前确认关联率</span><RatioValue value={data.process_metrics.pre_action_confirmed} /></div><div><span>执行一致率</span><RatioValue value={data.process_metrics.execution_consistent} /></div></div></section></div><div className="summary-evidence"><span>证据完整 <b>{data.evidence_counts.complete}</b></span><span>待观察 <b>{data.evidence_counts.pending}</b></span><span>行情缺失 <b>{data.evidence_counts.missing}</b></span></div><div className="summary-tags"><div><strong>系统标签</strong>{data.system_tags.length ? data.system_tags.map((item) => <span key={item.tag}>{item.tag} <b>{item.count}</b></span>) : <small>暂无标签</small>}</div><div><strong>手工标签</strong>{data.manual_tags.length ? data.manual_tags.map((item) => <span key={item.tag}>{item.tag} <b>{item.count}</b></span>) : <small>暂无标签</small>}</div></div></>}
  </section>;
}

function EvidenceDrawer({ tradeId, close }: { tradeId: string; close: () => void }) {
  const client = useQueryClient();
  const panel = useRef<HTMLElement>(null);
  const evidence = useQuery({
    queryKey: ["trade-evidence", tradeId],
    queryFn: () => apiRequest<TradeEvidence>(`/trade-results/${tradeId}/evidence`),
  });
  const [tagText, setTagText] = useState("");
  useEffect(() => {
    if (evidence.data) setTagText(evidence.data.result.manual_tags.join(" / "));
  }, [evidence.data]);
  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null;
    panel.current?.focus();
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") close();
      if (event.key !== "Tab" || !panel.current) return;
      const focusable = Array.from(panel.current.querySelectorAll<HTMLElement>("button, input, [href], [tabindex]:not([tabindex='-1'])"));
      if (!focusable.length) return;
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
      if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
    };
    document.addEventListener("keydown", onKey);
    return () => { document.removeEventListener("keydown", onKey); previous?.focus(); };
  }, [close]);
  const save = useMutation({
    mutationFn: () => {
      const tags = tagText.split("/").map((item) => item.trim()).filter(Boolean);
      return apiRequest<{ tags: string[]; version: number }>(`/trade-results/${tradeId}/tags`, {
        method: "PUT",
        headers: { "If-Match": `"${evidence.data?.result.annotation_version ?? 0}"`, "Idempotency-Key": crypto.randomUUID() },
        body: JSON.stringify({ tags }),
      });
    },
    onSuccess: async () => {
      await Promise.all([
        client.invalidateQueries({ queryKey: ["trade-evidence", tradeId] }),
        client.invalidateQueries({ queryKey: ["trade-results"] }),
        client.invalidateQueries({ queryKey: ["trade-results-summary"] }),
      ]);
    },
  });
  const row = evidence.data?.result;
  return <div className="evidence-backdrop" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) close(); }}>
    <aside ref={panel} tabIndex={-1} className="evidence-drawer" role="dialog" aria-modal="true" aria-labelledby="evidence-title">
      <header><div><p>成交证据</p><h2 id="evidence-title">{row ? `${row.instrument.name} ${row.side === "BUY" ? "买入" : "卖出"}` : "正在读取"}</h2></div><button className="icon-button" type="button" aria-label="关闭证据链" onClick={close}><X size={18} /></button></header>
      {evidence.isLoading && <div className="evidence-loading"><span /><span /><span /></div>}
      {evidence.isError && <div className="evidence-error"><WarningCircle size={24} /><p>证据链加载失败，请稍后重试。</p><button className="button-secondary" onClick={() => evidence.refetch()}>重新加载</button></div>}
      {row && evidence.data && <div className="evidence-body">
        <section className="evidence-fact-grid">
          <div><span>成交时间</span><strong>{new Date(row.executed_at).toLocaleString("zh-CN")}</strong></div>
          <div><span>账户</span><strong>{row.account_name}</strong></div>
          <div><span>价格 / 数量</span><strong>¥{row.price} / {row.quantity}股</strong></div>
          <div><span>费用 / 来源</span><strong>¥{row.total_fees} / {row.source}</strong></div>
        </section>
        <section><h3>取值与计算</h3>{(["5", "20", "60"] as const).map((horizon) => { const item = row.horizons[horizon]; return <div className="evidence-horizon" key={horizon}><strong>{horizon}D</strong><span>{item.target_date ?? "目标日尚未到达"}</span><span>股票 {item.stock_close ?? "缺失"}</span><span>指数 {item.benchmark_close ?? "缺失"}</span><MetricValue result={item} /></div>; })}<dl className="formula-list">{Object.entries(evidence.data.formulas).map(([key, formula]) => <div key={key}><dt>{key}</dt><dd>{formula}</dd></div>)}</dl><p className="evidence-source">数据来源：股票 {evidence.data.data_sources.stock.join("、") || "缺失"}，指数 {evidence.data.data_sources.benchmark.join("、") || "缺失"}，成交 {evidence.data.data_sources.trade.join("、")}</p></section>
        <section><h3>区间证据</h3><PathValue trade={row} /></section>
        <section><h3>过程核对</h3><div className="process-evidence">{Object.entries(evidence.data.process_evidence).map(([key, item]) => { const labels: Record<string, string> = { judgment: "正式判断", valuation: "有效估值", plan: "行动计划", confirmation: "投前确认", execution_consistency: "执行一致" }; const good = item.status === "PRESENT" || item.status === "PASS"; return <div key={key}><span>{labels[key]}</span><strong className={good ? "pass" : item.status === "NOT_EVALUABLE" ? "neutral" : "fail"}>{good ? "具备" : item.status === "NOT_EVALUABLE" ? "不可评估" : item.status === "FAIL" ? "不一致" : "缺失"}</strong><small>{item.reason ?? "证据已关联"}</small></div>; })}</div></section>
        <section><h3>关联记录</h3>{evidence.data.links.length ? <div className="evidence-links">{evidence.data.links.map((link) => <div key={`${link.kind}-${link.id}`}><LinkSimple size={15} /><span>{link.label}</span><time>{link.occurred_at ? new Date(link.occurred_at).toLocaleDateString("zh-CN") : "已关联"}</time></div>)}</div> : <p className="evidence-note">本笔成交没有关联判断、估值、计划或确认，成交事实仍然有效。</p>}</section>
        <section><h3>手工标签</h3><label className="evidence-tag-field"><span>使用 / 分隔，最多12个，每个最多20字</span><input className="field" value={tagText} onChange={(event) => setTagText(event.target.value)} placeholder="例如：计划内 / 分批执行" /></label>{save.isError && <p className="form-error">{save.error instanceof ApiError ? save.error.message : "标签保存失败"}</p>}<button className="button-primary" disabled={save.isPending} onClick={() => save.mutate()}>{save.isPending ? "保存中" : "保存标签"}</button></section>
      </div>}
    </aside>
  </div>;
}

export function ReviewPage() {
  const [filters, setFilters] = useState({ instrument: "", account: "", side: "", from: "", to: "", tag: "", reversed: false });
  const [windowDays, setWindowDays] = useState<30 | 90>(90);
  const [selected, setSelected] = useState<string | null>(null);
  const params = new URLSearchParams();
  if (filters.instrument) params.set("instrument_id", filters.instrument);
  if (filters.account) params.set("account_id", filters.account);
  if (filters.side) params.set("side", filters.side);
  if (filters.from) params.set("date_from", filters.from);
  if (filters.to) params.set("date_to", filters.to);
  if (filters.tag) params.set("tag", filters.tag);
  if (filters.reversed) params.set("include_reversed", "true");
  params.set("limit", "100");
  const query = useQuery({ queryKey: ["trade-results", filters], queryFn: () => apiRequest<TradeResultList>(`/trade-results?${params}`) });
  const instruments = useMemo(() => Array.from(new Map(query.data?.items.map((item) => [item.instrument.id, item.instrument]) ?? []).values()), [query.data]);
  const accounts = useMemo(() => Array.from(new Map(query.data?.items.map((item) => [item.account_id, item.account_name]) ?? [])), [query.data]);
  const set = (key: keyof typeof filters, value: string | boolean) => setFilters((current) => ({ ...current, [key]: value }));
  return <>
    <header className="trade-review-head"><div><p className="eyebrow">RESULT EVIDENCE</p><h1 className="page-title">交易复盘</h1><p className="page-subtitle">逐笔查看成交后的真实走势。5D、20D、60D均为股票涨跌，跑赢大盘以中证500为基准。</p></div><div className="benchmark-mark"><ChartLine size={18} /><span>基准</span><strong>{query.data?.benchmark.name ?? "中证500"}</strong><small>{query.data?.benchmark.code ?? "000905.SH"}</small></div></header>
    <section className="trade-filters" aria-label="交易结果筛选"><div className="trade-filter-title"><Funnel size={16} /><span>筛选</span></div><label><span>股票</span><select className="field" value={filters.instrument} onChange={(event) => set("instrument", event.target.value)}><option value="">全部股票</option>{instruments.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label><label><span>账户</span><select className="field" value={filters.account} onChange={(event) => set("account", event.target.value)}><option value="">全部账户</option>{accounts.map(([id, name]) => <option key={id} value={id}>{name}</option>)}</select></label><label><span>方向</span><select className="field" value={filters.side} onChange={(event) => set("side", event.target.value)}><option value="">全部方向</option><option value="BUY">买入</option><option value="SELL">卖出</option></select></label><label><span>开始日期</span><input type="date" className="field" value={filters.from} onChange={(event) => set("from", event.target.value)} /></label><label><span>结束日期</span><input type="date" className="field" value={filters.to} onChange={(event) => set("to", event.target.value)} /></label><label><span>手工标签</span><input className="field" value={filters.tag} onChange={(event) => set("tag", event.target.value)} placeholder="精确标签" /></label><label className="trade-check"><input type="checkbox" checked={filters.reversed} onChange={(event) => set("reversed", event.target.checked)} /><span>显示冲正</span></label><button type="button" className="button-secondary" onClick={() => setFilters({ instrument: "", account: "", side: "", from: "", to: "", tag: "", reversed: false })}><ArrowClockwise size={14} />重置</button></section>
    <DecisionSummary params={params} windowDays={windowDays} setWindowDays={setWindowDays} custom={Boolean(filters.from || filters.to)} />
    {query.isLoading && <div className="trade-skeleton" aria-label="正在加载"><span /><span /><span /><span /></div>}
    {query.isError && <div className="trade-message error"><WarningCircle size={26} /><h2>成交结果暂时无法读取</h2><p>账户事实不会受到影响，可以重新加载本页。</p><button className="button-secondary" onClick={() => query.refetch()}>重新加载</button></div>}
    {!query.isLoading && !query.isError && query.data?.items.length === 0 && <div className="trade-message"><ChartLine size={28} /><h2>暂无符合条件的成交</h2><p>先在账户事实导入真实成交，系统会按成交时间自动形成结果证据。</p></div>}
    {!!query.data?.items.length && <>
      <section className="trade-table-panel"><table className="trade-result-table"><thead><tr><th>日期</th><th>股票名称</th><th>方向</th><th>5D</th><th>20D</th><th>60D</th><th>跑赢大盘</th><th>买后回撤</th><th>卖后走势</th><th>标签</th><th>证据链</th></tr></thead><tbody>{query.data.items.map((trade) => <tr key={trade.trade_id} className={trade.reversed ? "reversed" : ""}><td><time>{trade.trade_date}</time><small>{new Date(trade.executed_at).toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit" })}</small></td><td><strong>{trade.instrument.name}</strong><small>{trade.instrument.canonical_code}</small></td><td><span className={`trade-side ${trade.side.toLowerCase()}`}>{trade.side === "BUY" ? "买入" : "卖出"}</span></td>{(["5", "20", "60"] as const).map((horizon) => <td key={horizon}><MetricValue result={trade.horizons[horizon]} /></td>)}<td><span className="excess-stack">{(["5", "20", "60"] as const).map((horizon) => <span key={horizon}><i>{horizon}D</i><MetricValue result={trade.horizons[horizon]} field="excess_return" /></span>)}</span></td><td>{trade.side === "BUY" ? <PathValue trade={trade} /> : <span className="trade-na">不适用</span>}</td><td>{trade.side === "SELL" ? <PathValue trade={trade} /> : <span className="trade-na">不适用</span>}</td><td><div className="trade-tags">{[...trade.system_tags, ...trade.manual_tags].slice(0, 3).map((tag) => <span key={tag}>{tag}</span>)}{trade.system_tags.length + trade.manual_tags.length > 3 && <small>+{trade.system_tags.length + trade.manual_tags.length - 3}</small>}</div></td><td><button className="evidence-button" type="button" onClick={() => setSelected(trade.trade_id)}><LinkSimple size={14} />查看证据</button></td></tr>)}</tbody></table></section>
      <div className="trade-card-list">{query.data.items.map((trade) => <article key={trade.trade_id}><header><div><strong>{trade.instrument.name}</strong><small>{trade.instrument.canonical_code}</small></div><span className={`trade-side ${trade.side.toLowerCase()}`}>{trade.side === "BUY" ? "买入" : "卖出"}</span><time>{trade.trade_date}</time></header><div className="trade-card-metrics">{(["5", "20", "60"] as const).map((horizon) => <div key={horizon}><span>{horizon}D</span><MetricValue result={trade.horizons[horizon]} /><small>超额 <MetricValue result={trade.horizons[horizon]} field="excess_return" /></small></div>)}</div><div className="trade-card-path"><span>{trade.side === "BUY" ? "买后回撤" : "卖后走势"}</span><PathValue trade={trade} /></div><footer><div className="trade-tags"><Tag size={13} />{[...trade.system_tags, ...trade.manual_tags].slice(0, 3).map((tag) => <span key={tag}>{tag}</span>)}</div><button className="evidence-button" onClick={() => setSelected(trade.trade_id)}><LinkSimple size={14} />查看证据</button></footer></article>)}</div>
    </>}
    {selected && <EvidenceDrawer tradeId={selected} close={() => setSelected(null)} />}
  </>;
}
