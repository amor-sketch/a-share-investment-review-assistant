import {
  ArrowRight,
  Binoculars,
  CalendarBlank,
  Crosshair,
  NotePencil,
  PencilSimple,
  Plus,
  Tag,
  WarningCircle,
  X,
} from "@phosphor-icons/react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";

import { StockSearch } from "../../features/stocks/StockSearch";
import { useRealtimeQuotes, type RealtimeQuote } from "../../features/market/realtime";
import { ApiError, apiRequest } from "../../services/api";
import type { Instrument } from "../../types/market";

type Track = "WAITING_PRICE" | "LONG_TERM";
type Opportunity = {
  id: string;
  status: string;
  track_type: Track;
  target_buy_price: string | null;
  priority: number;
  research_reason: string;
  next_action: string;
  review_at: string | null;
  tags: string[];
  version: number;
  updated_at: string;
  instrument: { id: string; name: string; canonical_code: string };
};

type OpportunityDraft = {
  track: Track;
  targetPrice: string;
  priority: string;
  reason: string;
  nextAction: string;
  reviewAt: string;
  tags: string;
  status: string;
};

const statusLabels: Record<string, string> = {
  INBOX: "待整理",
  RESEARCHING: "跟踪中",
  WAITING: "等待价格",
  READY: "条件临近",
  PAUSED: "暂停",
  REJECTED: "放弃",
};

const emptyDraft = (track: Track = "WAITING_PRICE"): OpportunityDraft => ({
  track,
  targetPrice: "",
  priority: "3",
  reason: "",
  nextAction: "",
  reviewAt: "",
  tags: "",
  status: track === "WAITING_PRICE" ? "WAITING" : "RESEARCHING",
});

const tagsFrom = (value: string) =>
  [...new Set(value.split(/[/，,]/).map((item) => item.trim()).filter(Boolean))].slice(0, 12);

function payload(draft: OpportunityDraft, instrumentId: string, version?: number) {
  return {
    instrument_id: instrumentId,
    status: draft.status,
    track_type: draft.track,
    target_buy_price: draft.track === "WAITING_PRICE" && draft.targetPrice ? draft.targetPrice : null,
    priority: Number(draft.priority),
    research_reason: draft.reason.trim(),
    next_action: draft.nextAction.trim(),
    review_at: draft.reviewAt ? `${draft.reviewAt}T09:00:00+08:00` : null,
    tags: tagsFrom(draft.tags),
    ...(version ? { version, change_reason: "更新机会跟踪记录" } : {}),
  };
}

export function OpportunitiesPage() {
  const client = useQueryClient();
  const [showRecorder, setShowRecorder] = useState(false);
  const [selected, setSelected] = useState<Instrument | null>(null);
  const [draft, setDraft] = useState<OpportunityDraft>(emptyDraft());
  const [editing, setEditing] = useState<Opportunity | null>(null);
  const query = useQuery({
    queryKey: ["opportunities"],
    queryFn: () => apiRequest<Opportunity[]>("/opportunities"),
  });
  const create = useMutation({
    mutationFn: () => apiRequest<Opportunity>("/opportunities", {
      method: "POST",
      headers: { "Idempotency-Key": crypto.randomUUID() },
      body: JSON.stringify(payload(draft, selected!.id)),
    }),
    onSuccess: async () => {
      setSelected(null);
      setDraft(emptyDraft());
      setShowRecorder(false);
      await client.invalidateQueries({ queryKey: ["opportunities"] });
      await client.invalidateQueries({ queryKey: ["dossiers"] });
    },
  });
  const update = useMutation({
    mutationFn: ({ item, values }: { item: Opportunity; values: OpportunityDraft }) =>
      apiRequest<Opportunity>(`/opportunities/${item.id}`, {
        method: "PUT",
        body: JSON.stringify(payload(values, item.instrument.id, item.version)),
      }),
    onSuccess: async () => {
      setEditing(null);
      await client.invalidateQueries({ queryKey: ["opportunities"] });
    },
  });

  const active = query.data?.filter((item) => !["PAUSED", "REJECTED"].includes(item.status)) ?? [];
  const waiting = active.filter((item) => item.track_type === "WAITING_PRICE");
  const observing = active.filter((item) => item.track_type === "LONG_TERM");
  const inactive = query.data?.filter((item) => ["PAUSED", "REJECTED"].includes(item.status)) ?? [];
  const quotes = useRealtimeQuotes(query.data?.map((item) => item.instrument.id) ?? []);
  const quoteByInstrument = new Map(quotes.data?.map((item) => [item.instrument_id, item]));

  return <div className="opportunity-page">
    <header className="opportunity-page-head">
      <div><p className="eyebrow">PRO TOOL 01</p><h1 className="page-title">机会池</h1><p className="page-subtitle">先记录为什么值得看，再区分等待买入价格与长期观察。</p></div>
      <button type="button" className="button-primary" onClick={() => setShowRecorder((value) => !value)}>{showRecorder ? <X size={15} /> : <Plus size={15} />}{showRecorder ? "收起" : "记录新标的"}</button>
    </header>

    {showRecorder && <OpportunityRecorder selected={selected} draft={draft} setDraft={setDraft} select={setSelected} save={() => create.mutate()} saving={create.isPending} error={create.error} />}

    <section className="opportunity-tracking-head">
      <div><h2>发现与跟踪</h2><p>每只股票只保留一条当前机会记录，研究证据继续沉淀到个股档案。</p></div>
      <div className="opportunity-counts"><span><strong>{waiting.length}</strong> 等待价格</span><span><strong>{observing.length}</strong> 长期观察</span></div>
    </section>

    {query.isLoading && <div className="opportunity-board-skeleton"><span /><span /><span /><span /></div>}
    {query.isError && <div className="memory-local-error"><WarningCircle size={24} /><p>机会池暂时无法读取。</p><button type="button" className="button-secondary" onClick={() => query.refetch()}>重新加载</button></div>}
    {!query.isLoading && !query.isError && query.data?.length === 0 && <div className="opportunity-empty"><Binoculars size={34} /><h2>还没有跟踪标的</h2><p>记录第一只你主动发现的股票，并决定是等待价格还是长期观察。</p><button type="button" className="button-primary" onClick={() => setShowRecorder(true)}><Plus size={15} />记录新标的</button></div>}
    {!query.isLoading && !query.isError && !!query.data?.length && <div className="opportunity-board">
      <OpportunityLane title="等待价格进行买入" description="已经形成买入意向，等待价格进入计划区间。" icon={<Crosshair size={19} />} items={waiting} edit={setEditing} quotes={quoteByInstrument} />
      <OpportunityLane title="长期观察" description="值得持续研究，但当前没有明确买入计划。" icon={<Binoculars size={19} />} items={observing} edit={setEditing} quotes={quoteByInstrument} />
    </div>}
    {inactive.length > 0 && <details className="opportunity-inactive"><summary>已暂停或放弃的标的（{inactive.length}）</summary><div>{inactive.map((item) => <OpportunityRow key={item.id} item={item} edit={setEditing} quote={quoteByInstrument.get(item.instrument.id)} />)}</div></details>}
    {editing && <OpportunityEditor item={editing} close={() => setEditing(null)} save={(values) => update.mutate({ item: editing, values })} saving={update.isPending} error={update.error} />}
  </div>;
}

function OpportunityRecorder({ selected, draft, setDraft, select, save, saving, error }: { selected: Instrument | null; draft: OpportunityDraft; setDraft: React.Dispatch<React.SetStateAction<OpportunityDraft>>; select: (stock: Instrument | null) => void; save: () => void; saving: boolean; error: Error | null }) {
  return <section className="opportunity-recorder" aria-label="记录新标的">
    <header><div><NotePencil size={20} /><div><h2>记录新标的</h2><p>搜索股票并留下最初的发现理由。</p></div></div><span>手工维护</span></header>
    <div className="opportunity-recorder-grid">
      <div className="opportunity-stock-search"><span>股票</span>{selected ? <button type="button" className="opportunity-selected-stock" onClick={() => select(null)}><strong>{selected.name}</strong><small>{selected.canonical_code}</small><X size={15} /></button> : <StockSearch autoFocus placeholder="搜索股票名称或代码" onSelect={select} />}</div>
      <label><span>跟踪方式</span><select className="field" value={draft.track} onChange={(event) => { const track = event.target.value as Track; setDraft((value) => ({ ...value, track, status: track === "WAITING_PRICE" ? "WAITING" : "RESEARCHING", targetPrice: track === "LONG_TERM" ? "" : value.targetPrice })); }}><option value="WAITING_PRICE">等待价格进行买入</option><option value="LONG_TERM">长期观察</option></select></label>
      <label><span>目标买入价</span><input className="field" type="number" min="0.001" step="0.001" disabled={draft.track === "LONG_TERM"} value={draft.targetPrice} onChange={(event) => setDraft((value) => ({ ...value, targetPrice: event.target.value }))} placeholder={draft.track === "LONG_TERM" ? "当前无买入计划" : "可暂时留空"} /></label>
      <label><span>优先级</span><select className="field" value={draft.priority} onChange={(event) => setDraft((value) => ({ ...value, priority: event.target.value }))}>{[1, 2, 3, 4, 5].map((value) => <option value={value} key={value}>P{value}</option>)}</select></label>
      <label className="wide"><span>发现理由</span><textarea className="field" value={draft.reason} onChange={(event) => setDraft((value) => ({ ...value, reason: event.target.value }))} placeholder="为什么现在把它放进机会池？" /></label>
      <label className="wide"><span>下一步跟踪</span><input className="field" value={draft.nextAction} onChange={(event) => setDraft((value) => ({ ...value, nextAction: event.target.value }))} placeholder="例如：阅读年报，等待业绩说明会" /></label>
      <label><span>复核日期</span><input className="field" type="date" value={draft.reviewAt} onChange={(event) => setDraft((value) => ({ ...value, reviewAt: event.target.value }))} /></label>
      <label><span>标签</span><input className="field" value={draft.tags} onChange={(event) => setDraft((value) => ({ ...value, tags: event.target.value }))} placeholder="行业 / 逻辑 / 来源" /></label>
    </div>
    {error && <p className="form-error">{error instanceof ApiError ? error.message : "保存失败，内容仍保留在当前页面。"}</p>}
    <footer><p>{draft.track === "WAITING_PRICE" ? "进入等待价格队列，可随时调整目标买入价。" : "进入长期观察队列，不要求填写买入价格。"}</p><button type="button" className="button-primary" disabled={!selected || !draft.reason.trim() || saving} onClick={save}>{saving ? "保存中" : "保存到机会池"}</button></footer>
  </section>;
}

function OpportunityLane({ title, description, icon, items, edit, quotes }: { title: string; description: string; icon: React.ReactNode; items: Opportunity[]; edit: (item: Opportunity) => void; quotes: Map<string, RealtimeQuote> }) {
  return <section className="opportunity-lane"><header><div className="opportunity-lane-title">{icon}<div><h2>{title}</h2><p>{description}</p></div></div><strong>{items.length}</strong></header>{items.length ? <div className="opportunity-rows">{items.map((item) => <OpportunityRow item={item} edit={edit} quote={quotes.get(item.instrument.id)} key={item.id} />)}</div> : <div className="opportunity-lane-empty">当前没有标的</div>}</section>;
}

function OpportunityRow({ item, edit, quote }: { item: Opportunity; edit: (item: Opportunity) => void; quote?: RealtimeQuote }) {
  return <article className="opportunity-row">
    <div className="opportunity-stock"><Link to={`/tools/stocks/${item.instrument.id}`}>{item.instrument.name}</Link><span>{item.instrument.canonical_code}</span></div>
    <div className="opportunity-row-main"><p>{item.research_reason || "尚未填写发现理由"}</p><div>{item.tags.slice(0, 4).map((tag) => <span key={tag}><Tag size={11} />{tag}</span>)}</div></div>
    <dl><div><dt>最新价格</dt><dd>{quote?.latest_price ? `¥${Number(quote.latest_price).toFixed(2)}` : "数据不足"}<small className="ml-1">{quote?.fallback ? "日线" : quote?.status === "LIVE" ? "实时" : "收盘"}</small></dd></div><div><dt>{item.track_type === "WAITING_PRICE" ? "目标价" : "跟踪状态"}</dt><dd>{item.track_type === "WAITING_PRICE" ? item.target_buy_price ? `¥${Number(item.target_buy_price).toFixed(2)}` : "待设定" : statusLabels[item.status]}</dd></div><div><dt>下一步</dt><dd>{item.next_action || "待安排"}</dd></div><div><dt>复核</dt><dd>{item.review_at?.slice(0, 10) ?? "未设置"}</dd></div></dl>
    <div className="opportunity-row-actions"><span className="opportunity-priority">P{item.priority}</span><button type="button" aria-label={`编辑${item.instrument.name}`} onClick={() => edit(item)}><PencilSimple size={15} /></button><Link to={`/tools/stocks/${item.instrument.id}`} aria-label={`进入${item.instrument.name}个股档案`}><ArrowRight size={16} /></Link></div>
  </article>;
}

function OpportunityEditor({ item, close, save, saving, error }: { item: Opportunity; close: () => void; save: (draft: OpportunityDraft) => void; saving: boolean; error: Error | null }) {
  const [draft, setDraft] = useState<OpportunityDraft>({ track: item.track_type, targetPrice: item.target_buy_price ?? "", priority: String(item.priority), reason: item.research_reason, nextAction: item.next_action, reviewAt: item.review_at?.slice(0, 10) ?? "", tags: item.tags.join(" / "), status: item.status });
  return <div className="memory-dialog-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) close(); }}><section className="memory-dialog opportunity-editor" role="dialog" aria-modal="true" aria-labelledby="opportunity-editor-title"><header><div><h2 id="opportunity-editor-title">更新 {item.instrument.name}</h2><p>{item.instrument.canonical_code}</p></div><button className="icon-button" type="button" aria-label="关闭" onClick={close}><X size={17} /></button></header><div className="opportunity-editor-grid"><label><span>跟踪方式</span><select className="field" value={draft.track} onChange={(event) => { const track = event.target.value as Track; setDraft((value) => ({ ...value, track, targetPrice: track === "LONG_TERM" ? "" : value.targetPrice, status: track === "WAITING_PRICE" ? "WAITING" : "RESEARCHING" })); }}><option value="WAITING_PRICE">等待价格进行买入</option><option value="LONG_TERM">长期观察</option></select></label><label><span>状态</span><select className="field" value={draft.status} onChange={(event) => setDraft((value) => ({ ...value, status: event.target.value }))}>{Object.entries(statusLabels).map(([value, label]) => <option value={value} key={value}>{label}</option>)}</select></label><label><span>目标买入价</span><input className="field" type="number" min="0.001" step="0.001" disabled={draft.track === "LONG_TERM"} value={draft.targetPrice} onChange={(event) => setDraft((value) => ({ ...value, targetPrice: event.target.value }))} /></label><label><span>优先级</span><select className="field" value={draft.priority} onChange={(event) => setDraft((value) => ({ ...value, priority: event.target.value }))}>{[1, 2, 3, 4, 5].map((value) => <option value={value} key={value}>P{value}</option>)}</select></label><label className="wide"><span>发现理由</span><textarea className="field" value={draft.reason} onChange={(event) => setDraft((value) => ({ ...value, reason: event.target.value }))} /></label><label className="wide"><span>下一步跟踪</span><input className="field" value={draft.nextAction} onChange={(event) => setDraft((value) => ({ ...value, nextAction: event.target.value }))} /></label><label><span><CalendarBlank size={13} />复核日期</span><input className="field" type="date" value={draft.reviewAt} onChange={(event) => setDraft((value) => ({ ...value, reviewAt: event.target.value }))} /></label><label><span>标签</span><input className="field" value={draft.tags} onChange={(event) => setDraft((value) => ({ ...value, tags: event.target.value }))} /></label></div>{error && <p className="form-error">{error instanceof ApiError ? error.message : "更新失败，请重试。"}</p>}<footer><Link className="button-secondary" to={`/tools/stocks/${item.instrument.id}`}>打开个股档案</Link><button type="button" className="button-primary" disabled={!draft.reason.trim() || saving} onClick={() => save(draft)}>{saving ? "保存中" : "保存更新"}</button></footer></section></div>;
}
