import {
  Archive,
  ArrowClockwise,
  CaretDown,
  CaretUp,
  ClockCounterClockwise,
  FloppyDisk,
  NotePencil,
  PencilSimple,
  Question,
  X,
} from "@phosphor-icons/react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router";

import { useAuth } from "../auth/AuthProvider";
import { ApiError, apiRequest } from "../../services/api";
import type { MemoryNoteKind, MemoryNoteVersion, TimelineEntry, TimelineResponse } from "../../types/memory";
import type { Instrument } from "../../types/market";
import { memoryDraftKey } from "./drafts";

const kindLabel: Record<MemoryNoteKind, string> = {
  IDEA: "想法",
  QUESTION: "困惑",
  OBSERVATION: "观察",
  TO_VERIFY: "待验证",
};
const groups = [
  ["ALL", "全部"], ["MEMORY", "手写记录"], ["RESEARCH", "研究决策"],
  ["PLAN", "计划确认"], ["TRADE", "成交账户"], ["CYCLE", "投资周期"],
] as const;
type Draft = { kind: MemoryNoteKind; body: string; tags: string; occurredAt: string };

function localDateTime(value = new Date()) {
  const offset = value.getTimezoneOffset() * 60000;
  return new Date(value.getTime() - offset).toISOString().slice(0, 16);
}

function parseTags(value: string) {
  return Array.from(new Map(value.split(/[/，,]/).map((item) => item.trim()).filter(Boolean).map((item) => [item.toLocaleLowerCase(), item])).values()).slice(0, 12);
}

type TimelineInstrument = Pick<Instrument, "id" | "name" | "canonical_code">;

export function MemoryTimeline({ instrument, embedded = false }: { instrument: TimelineInstrument; embedded?: boolean }) {
  const client = useQueryClient();
  const { user } = useAuth();
  const draftKey = memoryDraftKey(user?.id ?? "anonymous", instrument.id);
  const emptyDraft = useMemo<Draft>(() => ({ kind: "IDEA", body: "", tags: "", occurredAt: localDateTime() }), []);
  const [draft, setDraft] = useState<Draft>(emptyDraft);
  const [showTime, setShowTime] = useState(false);
  const [group, setGroup] = useState("ALL");
  const [kind, setKind] = useState("");
  const [tag, setTag] = useState("");
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState<"desc" | "asc">("desc");
  const [includeArchived, setIncludeArchived] = useState(false);
  const [editing, setEditing] = useState<TimelineEntry | null>(null);
  const [versionsFor, setVersionsFor] = useState<TimelineEntry | null>(null);

  useEffect(() => {
    try {
      const saved = JSON.parse(localStorage.getItem(draftKey) ?? "null") as Draft | null;
      setDraft(saved ?? { ...emptyDraft, occurredAt: localDateTime() });
    } catch { setDraft({ ...emptyDraft, occurredAt: localDateTime() }); }
  }, [draftKey, emptyDraft]);
  useEffect(() => {
    if (draft.body || draft.tags) localStorage.setItem(draftKey, JSON.stringify(draft));
    else localStorage.removeItem(draftKey);
  }, [draft, draftKey]);

  const params = new URLSearchParams({ instrument_id: instrument.id, sort, limit: "100" });
  if (group !== "ALL") params.set("source_group", group);
  if (kind) params.set("note_kind", kind);
  if (tag) params.set("tag", tag);
  if (query) params.set("q", query);
  if (includeArchived) params.set("include_archived", "true");
  const timeline = useQuery({
    queryKey: ["timeline", instrument.id, group, kind, tag, query, sort, includeArchived],
    queryFn: () => apiRequest<TimelineResponse>(`/timeline?${params}`),
  });
  const refresh = async () => Promise.all([
    client.invalidateQueries({ queryKey: ["timeline", instrument.id] }),
    client.invalidateQueries({ queryKey: ["dossiers"] }),
  ]);
  const create = useMutation({
    mutationFn: () => apiRequest(`/stocks/${instrument.id}/memory-notes`, {
      method: "POST", headers: { "Idempotency-Key": crypto.randomUUID() },
      body: JSON.stringify({ kind: draft.kind, body: draft.body, tags: parseTags(draft.tags), occurred_at: new Date(draft.occurredAt).toISOString() }),
    }),
    onSuccess: async () => {
      setDraft({ ...emptyDraft, occurredAt: localDateTime() });
      localStorage.removeItem(draftKey);
      await refresh();
    },
  });
  function saveFromKeyboard(event: React.KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
      event.preventDefault();
      if (draft.body.trim()) create.mutate();
    }
  }
  return <section className={`memory-timeline-workspace ${embedded ? "embedded" : ""}`}>
    <header className="memory-stock-head">
      <div><span>当前股票</span><h2>{instrument.name}</h2><small>{instrument.canonical_code}</small></div>
      {embedded ? <Link to={`/tools/memory?instrument_id=${instrument.id}`} className="button-secondary">在投资记忆中打开</Link> : <Link to={`/tools/stocks/${instrument.id}?tab=timeline`} className="button-secondary">打开个股档案</Link>}
    </header>
    <section className="memory-composer" aria-label="新增投资记忆">
      <div className="memory-kind-switch" aria-label="记录类型">{(Object.keys(kindLabel) as MemoryNoteKind[]).map((value) => <button type="button" key={value} className={draft.kind === value ? "active" : ""} onClick={() => setDraft((current) => ({ ...current, kind: value }))}>{kindLabel[value]}</button>)}</div>
      <label><span className="sr-only">记录正文</span><textarea className="field" value={draft.body} maxLength={20000} onKeyDown={saveFromKeyboard} onChange={(event) => setDraft((current) => ({ ...current, body: event.target.value }))} placeholder="写下此刻的想法、困惑或需要验证的事实。Ctrl+Enter 保存。" /></label>
      <div className="memory-composer-foot"><label><span>标签</span><input className="field" value={draft.tags} onChange={(event) => setDraft((current) => ({ ...current, tags: event.target.value }))} placeholder="用 / 分隔，最多12个" /></label><button type="button" className="memory-time-toggle" onClick={() => setShowTime((value) => !value)}><ClockCounterClockwise size={14} />{showTime ? "收起时间" : "调整时间"}{showTime ? <CaretUp size={12} /> : <CaretDown size={12} />}</button>{showTime && <label><span>记录时间</span><input className="field" required type="datetime-local" value={draft.occurredAt} onChange={(event) => setDraft((current) => ({ ...current, occurredAt: event.target.value }))} /></label>}<button type="button" className="button-primary" disabled={!draft.body.trim() || !draft.occurredAt || create.isPending} onClick={() => create.mutate()}><FloppyDisk size={15} />{create.isPending ? "保存中" : "保存记录"}</button></div>
      {create.isError && <p className="form-error">{create.error instanceof ApiError ? create.error.message : "记录保存失败，正文已为你保留。"}</p>}
    </section>
    <nav className="memory-filters" aria-label="时间线筛选"><div>{groups.map(([value, label]) => <button type="button" key={value} className={group === value ? "active" : ""} onClick={() => setGroup(value)}>{label}</button>)}</div><label><span>搜索内容</span><input className="field" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="搜索正文" /></label><label><span>手写类型</span><select className="field" value={kind} onChange={(event) => setKind(event.target.value)}><option value="">全部类型</option>{Object.entries(kindLabel).map(([value, label]) => <option value={value} key={value}>{label}</option>)}</select></label><label><span>标签</span><input className="field" value={tag} onChange={(event) => setTag(event.target.value)} placeholder="精确标签" /></label><button className="button-secondary" type="button" onClick={() => setSort((value) => value === "desc" ? "asc" : "desc")}>{sort === "desc" ? <CaretDown size={14} /> : <CaretUp size={14} />}{sort === "desc" ? "最新在上" : "最早在上"}</button><label className="memory-archive-check"><input type="checkbox" checked={includeArchived} onChange={(event) => setIncludeArchived(event.target.checked)} />显示归档</label></nav>
    {timeline.isLoading && <div className="memory-timeline-skeleton"><span /><span /><span /><span /></div>}
    {timeline.isError && <div className="memory-local-error"><Question size={24} /><p>时间线暂时无法读取，记录器仍可继续使用。</p><button type="button" className="button-secondary" onClick={() => timeline.refetch()}><ArrowClockwise size={14} />重新加载</button></div>}
    {!timeline.isLoading && !timeline.isError && !timeline.data?.items.length && <div className="memory-empty"><NotePencil size={30} /><h3>这只股票还没有时间线记录</h3><p>写下第一条想法后，研究、计划和交易证据会在这里按时间汇合。</p></div>}
    {!!timeline.data?.items.length && <ol className="memory-timeline-list">{timeline.data.items.map((entry) => <li key={entry.id} className={`${entry.editable ? "manual" : "system"} ${entry.archived ? "archived" : ""}`}><time>{new Date(entry.occurred_at).toLocaleString("zh-CN", { year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" })}</time><span className="memory-timeline-rail" /><article><header><div><span className="memory-source">{entry.note_kind ? kindLabel[entry.note_kind] : entry.source_label}</span>{entry.archived && <span className="memory-source muted">已归档</span>}</div>{entry.editable && <div className="memory-row-actions"><button type="button" onClick={() => setEditing(entry)}><PencilSimple size={14} />编辑</button><button type="button" onClick={() => setVersionsFor(entry)}>v{entry.version} 历史</button></div>}</header><h3>{entry.title}</h3>{entry.summary && <p>{entry.summary}</p>}{entry.tags.length > 0 && <footer>{entry.tags.map((item) => <span key={item}>{item}</span>)}</footer>}</article></li>)}</ol>}
    {editing && <EditNote entry={editing} close={() => setEditing(null)} saved={refresh} />}
    {versionsFor && <VersionDrawer entry={versionsFor} close={() => setVersionsFor(null)} />}
  </section>;
}

function EditNote({ entry, close, saved }: { entry: TimelineEntry; close: () => void; saved: () => Promise<unknown> }) {
  const [draft, setDraft] = useState({ kind: entry.note_kind ?? "IDEA", body: entry.summary ?? "", tags: entry.tags.join(" / "), occurredAt: localDateTime(new Date(entry.occurred_at)) });
  const update = useMutation({ mutationFn: () => apiRequest(`/memory-notes/${entry.source_id}`, { method: "PUT", headers: { "If-Match": `"${entry.version}"`, "Idempotency-Key": crypto.randomUUID() }, body: JSON.stringify({ kind: draft.kind, body: draft.body, tags: parseTags(draft.tags), occurred_at: new Date(draft.occurredAt).toISOString() }) }), onSuccess: async () => { await saved(); close(); } });
  const archive = useMutation({ mutationFn: () => apiRequest(`/memory-notes/${entry.source_id}/archive`, { method: "POST", headers: { "If-Match": `"${entry.version}"`, "Idempotency-Key": crypto.randomUUID() } }), onSuccess: async () => { await saved(); close(); } });
  return <div className="memory-dialog-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) close(); }}><section className="memory-dialog" role="dialog" aria-modal="true" aria-labelledby="memory-edit-title"><header><h2 id="memory-edit-title">编辑手写记录</h2><button className="icon-button" type="button" aria-label="关闭" onClick={close}><X size={17} /></button></header><label><span>类型</span><select className="field" value={draft.kind} onChange={(event) => setDraft((current) => ({ ...current, kind: event.target.value as MemoryNoteKind }))}>{Object.entries(kindLabel).map(([value, label]) => <option value={value} key={value}>{label}</option>)}</select></label><label><span>正文</span><textarea className="field" value={draft.body} onChange={(event) => setDraft((current) => ({ ...current, body: event.target.value }))} /></label><label><span>标签</span><input className="field" value={draft.tags} onChange={(event) => setDraft((current) => ({ ...current, tags: event.target.value }))} /></label><label><span>记录时间</span><input className="field" required type="datetime-local" value={draft.occurredAt} onChange={(event) => setDraft((current) => ({ ...current, occurredAt: event.target.value }))} /></label>{(update.isError || archive.isError) && <p className="form-error">{(update.error instanceof ApiError ? update.error.message : archive.error instanceof ApiError ? archive.error.message : "操作失败，内容没有丢失。")}</p>}<footer><button type="button" className="button-secondary memory-danger" disabled={archive.isPending} onClick={() => archive.mutate()}><Archive size={14} />归档</button><button type="button" className="button-primary" disabled={!draft.body.trim() || !draft.occurredAt || update.isPending} onClick={() => update.mutate()}>{update.isPending ? "保存中" : "保存新版本"}</button></footer></section></div>;
}

function VersionDrawer({ entry, close }: { entry: TimelineEntry; close: () => void }) {
  const panel = useRef<HTMLElement>(null);
  const versions = useQuery({ queryKey: ["memory-note-versions", entry.source_id], queryFn: () => apiRequest<MemoryNoteVersion[]>(`/memory-notes/${entry.source_id}/versions`) });
  useEffect(() => { panel.current?.focus(); }, []);
  return <div className="memory-dialog-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) close(); }}><aside ref={panel} tabIndex={-1} className="memory-version-drawer" role="dialog" aria-modal="true" aria-labelledby="memory-version-title"><header><div><span>不可变版本</span><h2 id="memory-version-title">修改历史</h2></div><button className="icon-button" type="button" aria-label="关闭版本历史" onClick={close}><X size={17} /></button></header>{versions.isLoading && <div className="memory-timeline-skeleton"><span /><span /><span /></div>}{versions.isError && <div className="memory-local-error"><p>版本历史读取失败。</p></div>}<div className="memory-version-list">{versions.data?.map((version) => <article key={version.id}><header><strong>v{version.version_no} {kindLabel[version.kind]}</strong><time>{new Date(version.created_at).toLocaleString("zh-CN")}</time></header><p>{version.body}</p><small>记录时间 {new Date(version.occurred_at).toLocaleString("zh-CN")}</small>{version.tags.length > 0 && <footer>{version.tags.join(" / ")}</footer>}</article>)}</div></aside></div>;
}
