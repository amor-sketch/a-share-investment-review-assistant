import { Brain, FolderOpen, MagnifyingGlass, WarningCircle } from "@phosphor-icons/react";
import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { useSearchParams } from "react-router";

import { useAuth } from "../../features/auth/AuthProvider";
import { MemoryTimeline } from "../../features/memory/MemoryTimeline";
import { hasMemoryDraft, memoryDraftKey } from "../../features/memory/drafts";
import { StockSearch } from "../../features/stocks/StockSearch";
import { apiRequest } from "../../services/api";
import type { Instrument } from "../../types/market";

type MemoryDossier = {
  instrument: Instrument;
  is_held: boolean;
  memory_note_count: number;
  last_activity_at: string;
};
type DossierResponse = { items: MemoryDossier[]; held_count: number; other_count: number; next_cursor: string | null };

export function MemoryPage() {
  const { user } = useAuth();
  const [params, setParams] = useSearchParams();
  const selectedId = params.get("instrument_id") ?? "";
  const [search, setSearch] = useState("");
  const dossiers = useQuery({
    queryKey: ["dossiers", "memory"],
    queryFn: () => apiRequest<DossierResponse>("/dossiers?scope=all&limit=100"),
  });
  const items = useMemo(() => (dossiers.data?.items ?? []).filter((item) => !search.trim() || item.instrument.name.includes(search.trim()) || item.instrument.canonical_code.toLowerCase().includes(search.trim().toLowerCase())), [dossiers.data, search]);
  const selected = dossiers.data?.items.find((item) => item.instrument.id === selectedId)?.instrument;
  const selectedStock = useQuery({
    queryKey: ["stock", selectedId, "memory"],
    queryFn: () => apiRequest<Instrument>(`/stocks/${selectedId}`),
    enabled: Boolean(selectedId) && !selected,
  });
  const instrument = selected ?? selectedStock.data;

  function selectStock(next: Instrument) {
    if (next.id === selectedId) return;
    if (selectedId && user && hasMemoryDraft(user.id, selectedId)) {
      const keep = window.confirm("当前股票还有未保存内容。确定后会保留草稿并切换股票。");
      if (!keep) {
        const discard = window.confirm("是否放弃当前草稿并切换股票？");
        if (!discard) return;
        localStorage.removeItem(memoryDraftKey(user.id, selectedId));
      }
    }
    setParams({ instrument_id: next.id });
  }

  return <>
    <header className="memory-page-head"><div><p className="eyebrow">PRO TOOL 03</p><h1 className="page-title">投资记忆</h1><p className="page-subtitle">选择一只股票，把系统证据与你随时记录的想法放进同一条时间线。</p></div></header>
    <div className="memory-page-layout">
      <aside className="memory-stock-library">
        <header><div><FolderOpen size={17} /><h2>股票档案</h2></div><span>{dossiers.data?.items.length ?? 0}</span></header>
        <div className="memory-stock-search"><label><MagnifyingGlass size={15} /><input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="筛选已有档案" aria-label="筛选已有股票档案" /></label><StockSearch placeholder="搜索全市场股票" onSelect={selectStock} /></div>
        {dossiers.isLoading && <div className="memory-library-skeleton"><span /><span /><span /><span /></div>}
        {dossiers.isError && <div className="memory-library-error"><WarningCircle size={21} /><p>股票档案暂时无法读取。</p><button type="button" className="button-secondary" onClick={() => dossiers.refetch()}>重新加载</button></div>}
        {!dossiers.isLoading && !dossiers.isError && !items.length && <div className="memory-library-empty">没有匹配的已有档案，可通过上方全市场搜索选择股票。</div>}
        <div className="memory-stock-list">{items.map((item) => <button type="button" key={item.instrument.id} className={selectedId === item.instrument.id ? "active" : ""} onClick={() => selectStock(item.instrument)}><div><strong>{item.instrument.name}</strong><span>{item.instrument.canonical_code}</span></div><small>{item.is_held ? "当前持仓" : "研究与历史"}</small><footer><span>{item.memory_note_count} 条手写记录</span><time>{new Date(item.last_activity_at).toLocaleDateString("zh-CN")}</time></footer></button>)}</div>
      </aside>
      <main className="memory-main-stage">
        {!selectedId && <div className="memory-selection-empty"><Brain size={36} weight="duotone" /><h2>先选择一只股票</h2><p>系统不会自动替你选择，避免把想法记录到错误的股票。</p></div>}
        {selectedId && selectedStock.isLoading && !selected && <div className="memory-timeline-skeleton"><span /><span /><span /><span /></div>}
        {selectedId && selectedStock.isError && !selected && <div className="memory-selection-empty"><WarningCircle size={30} /><h2>股票信息读取失败</h2><button type="button" className="button-secondary" onClick={() => selectedStock.refetch()}>重新加载</button></div>}
        {instrument && <MemoryTimeline instrument={instrument} />}
      </main>
    </div>
  </>;
}
