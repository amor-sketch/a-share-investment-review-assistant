import { ArrowLeft, Binoculars, Check, Plus } from "@phosphor-icons/react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useParams, useSearchParams } from "react-router";

import { JudgmentPanel } from "../../features/decisions/JudgmentPanel";
import { PlansPanel } from "../../features/decisions/PlansPanel";
import { ApiError, apiRequest } from "../../services/api";
import type { InstrumentDetail, WatchlistItem } from "../../types/market";
import type { Position } from "../../types/portfolio";

const tabs = [
  { key: "overview", label: "概览" },
  { key: "judgment", label: "判断" },
  { key: "plan", label: "计划" },
  { key: "position", label: "持仓" },
  { key: "history", label: "历史" },
] as const;

const boardLabel = {
  MAIN: "主板",
  CHINEXT: "创业板",
  STAR: "科创板",
} as const;

export function StockDetailPage() {
  const { instrumentId = "" } = useParams();
  const [searchParams, setSearchParams] = useSearchParams();
  const queryClient = useQueryClient();
  const activeTab = searchParams.get("tab") ?? "overview";

  const stock = useQuery({
    queryKey: ["stock", instrumentId],
    queryFn: () => apiRequest<InstrumentDetail>(`/stocks/${instrumentId}`),
    enabled: Boolean(instrumentId),
  });
  const positions = useQuery({
    queryKey: ["positions", instrumentId],
    queryFn: () =>
      apiRequest<Position[]>(`/positions?instrument_id=${instrumentId}`),
    enabled: Boolean(instrumentId) && activeTab === "position",
  });
  const timeline = useQuery({
    queryKey: ["timeline", instrumentId],
    queryFn: () =>
      apiRequest<
        {
          id: string;
          source_type: string;
          occurred_at: string;
          title: string;
          summary: string | null;
        }[]
      >(`/timeline?instrument_id=${instrumentId}`),
    enabled: Boolean(instrumentId) && activeTab === "history",
  });

  const add = useMutation({
    mutationFn: () =>
      apiRequest<WatchlistItem>("/watchlist", {
        method: "POST",
        body: JSON.stringify({ instrument_id: instrumentId }),
      }),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["stock", instrumentId] }),
        queryClient.invalidateQueries({ queryKey: ["watchlist"] }),
      ]);
    },
  });

  if (stock.isLoading) {
    return <p className="rounded-2xl border border-line bg-paper p-6 text-sm text-ink-600">正在读取股票档案…</p>;
  }
  if (stock.isError || !stock.data) {
    return (
      <section className="rounded-2xl border border-red-200 bg-red-50 p-6">
        <h1 className="m-0 text-xl font-semibold">无法打开股票档案</h1>
        <p className="mb-0 mt-2 text-sm text-red-800">
          {stock.error instanceof ApiError ? stock.error.message : "请返回自选列表后重试。"}
        </p>
      </section>
    );
  }

  const instrument = stock.data;
  return (
    <>
      <Link to="/watchlist" className="mb-5 inline-flex min-h-10 items-center gap-2 text-sm font-medium text-ink-600 hover:text-ink-950">
        <ArrowLeft size={17} aria-hidden />
        返回自选
      </Link>
      <header className="flex flex-col justify-between gap-5 sm:flex-row sm:items-start">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="m-0 text-2xl font-semibold tracking-tight sm:text-3xl">{instrument.name}</h1>
            {instrument.is_st && <span className="rounded-md bg-red-100 px-2 py-1 text-xs font-semibold text-red-800">风险警示</span>}
          </div>
          <p className="mb-0 mt-2 text-sm text-ink-600">
            {instrument.canonical_code} · {instrument.exchange === "SSE" ? "上海证券交易所" : "深圳证券交易所"} · {instrument.security_type === "ETF" ? "场内ETF" : boardLabel[instrument.board]}
          </p>
        </div>
        {instrument.watchlist ? (
          <span className="inline-flex min-h-11 items-center gap-2 rounded-lg bg-jade-100 px-4 text-sm font-semibold text-jade-700">
            <Check size={17} weight="bold" aria-hidden />
            已在自选
          </span>
        ) : (
          <button
            type="button"
            disabled={add.isPending}
            onClick={() => add.mutate()}
            className="inline-flex min-h-11 items-center justify-center gap-2 rounded-lg bg-jade-700 px-4 text-sm font-semibold text-white disabled:opacity-60"
          >
            <Plus size={17} weight="bold" aria-hidden />
            {add.isPending ? "正在添加" : "加入自选"}
          </button>
        )}
      </header>

      {add.isError && (
        <p role="alert" className="mt-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
          {add.error instanceof ApiError ? add.error.message : "添加失败，请稍后重试。"}
        </p>
      )}

      <nav className="mt-7 flex gap-1 overflow-x-auto border-b border-line" aria-label="股票详情">
        {tabs.map((tab) => (
          <button
            key={tab.key}
            type="button"
            onClick={() => setSearchParams(tab.key === "overview" ? {} : { tab: tab.key })}
            className={`min-h-11 shrink-0 border-b-2 px-4 text-sm font-semibold ${
              activeTab === tab.key
                ? "border-jade-700 text-jade-700"
                : "border-transparent text-ink-600 hover:text-ink-950"
            }`}
          >
            {tab.label}
          </button>
        ))}
      </nav>

      {activeTab === "overview" ? (
        <div className="mt-5 grid gap-4 lg:grid-cols-[1.2fr_0.8fr]">
          <section className="rounded-2xl border border-line bg-paper p-5 shadow-soft sm:p-6">
            <h2 className="m-0 text-lg font-semibold">证券档案</h2>
            <dl className="mt-5 grid grid-cols-2 gap-x-5 gap-y-5 text-sm sm:grid-cols-3">
              <div><dt className="text-ink-600">证券类型</dt><dd className="m-0 mt-1 font-semibold">{instrument.security_type === "ETF" ? "场内ETF" : "股票"}</dd></div>
              <div><dt className="text-ink-600">所属板块</dt><dd className="m-0 mt-1 font-semibold">{boardLabel[instrument.board]}</dd></div>
              <div><dt className="text-ink-600">交易币种</dt><dd className="m-0 mt-1 font-semibold">人民币</dd></div>
              <div><dt className="text-ink-600">申报单位</dt><dd className="m-0 mt-1 font-semibold">{instrument.lot_size} 份/股</dd></div>
              <div><dt className="text-ink-600">价格步长</dt><dd className="m-0 mt-1 font-semibold">{instrument.price_tick} 元</dd></div>
              <div><dt className="text-ink-600">上市日期</dt><dd className="m-0 mt-1 font-semibold">{instrument.listed_on ?? "待同步"}</dd></div>
            </dl>
          </section>
          <section className="rounded-2xl bg-ink-950 p-5 text-white sm:p-6">
            <Binoculars size={26} weight="duotone" aria-hidden />
            <h2 className="mb-0 mt-4 text-lg font-semibold">研究状态</h2>
            <p className="mb-0 mt-2 text-sm leading-6 text-white/70">
              {instrument.watchlist
                ? "这只股票已经进入你的观察清单。下一阶段可在此发布判断并设置复核日期。"
                : "尚未加入自选。加入后可以持续积累判断、计划与历史记录。"}
            </p>
          </section>
        </div>
      ) : activeTab === "judgment" ? (
        <div className="mt-5">
          <JudgmentPanel instrumentId={instrument.id} />
        </div>
      ) : activeTab === "plan" ? (
        <div className="mt-5">
          <PlansPanel instrumentId={instrument.id} />
        </div>
      ) : activeTab === "position" ? (
        <section className="mt-5 rounded-2xl border border-line bg-paper p-5 shadow-soft sm:p-6">
          <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
            <div>
              <h2 className="m-0 text-lg font-semibold">账户持仓</h2>
              <p className="mb-0 mt-1 text-sm text-ink-600">数量与成本均由成交事实重建，不能在此直接修改。</p>
            </div>
            <Link to="/portfolio" className="inline-flex min-h-10 items-center justify-center rounded-lg bg-ink-950 px-4 text-sm font-semibold text-white">
              前往组合记录成交
            </Link>
          </div>
          {!positions.isLoading && positions.data?.length === 0 && (
            <p className="mb-0 mt-5 rounded-xl bg-canvas p-4 text-sm text-ink-600">当前账户中没有这只证券的持仓。</p>
          )}
          <div className="mt-5 grid gap-3 sm:grid-cols-2">
            {positions.data?.map((position) => (
              <article key={position.id} className="rounded-xl border border-line p-4">
                <p className="m-0 text-xs text-ink-600">人民币账户</p>
                <p className="mb-0 mt-2 text-lg font-semibold">{Number(position.quantity).toLocaleString("zh-CN")} 股/份</p>
                <dl className="mt-4 grid grid-cols-2 gap-3 text-sm">
                  <div><dt className="text-ink-600">当日可卖</dt><dd className="m-0 mt-1 font-semibold">{Number(position.sellable_quantity).toLocaleString("zh-CN")}</dd></div>
                  <div><dt className="text-ink-600">平均成本</dt><dd className="m-0 mt-1 font-semibold">¥{Number(position.average_cost).toFixed(2)}</dd></div>
                  <div><dt className="text-ink-600">已实现盈亏</dt><dd className="m-0 mt-1 font-semibold">¥{Number(position.realized_pnl).toFixed(2)}</dd></div>
                </dl>
              </article>
            ))}
          </div>
        </section>
      ) : activeTab === "history" ? (
        <section className="mt-5 rounded-2xl border border-line bg-paper p-5 shadow-soft sm:p-6">
          <h2 className="m-0 text-lg font-semibold">完整时间线</h2>
          <p className="mb-0 mt-1 text-sm text-ink-600">判断、计划、确认、成交、公司行动、投资周期和正式复盘按发生时间统一排列。</p>
          {!timeline.isLoading && timeline.data?.length === 0 && (
            <p className="mb-0 mt-5 rounded-xl bg-canvas p-4 text-sm text-ink-600">这只股票还没有正式历史记录。</p>
          )}
          <ol className="m-0 mt-6 list-none space-y-0 p-0">
            {timeline.data?.map((entry) => (
              <li key={entry.id} className="relative border-l border-line pb-6 pl-6 last:pb-0">
                <span className="absolute -left-1.5 top-1 size-3 rounded-full border-2 border-paper bg-jade-700" />
                <p className="m-0 text-xs text-ink-600">{new Date(entry.occurred_at).toLocaleString("zh-CN")}</p>
                <h3 className="mb-0 mt-1 text-sm font-semibold">{entry.title}</h3>
                {entry.summary && <p className="mb-0 mt-1 text-sm leading-6 text-ink-600">{entry.summary}</p>}
              </li>
            ))}
          </ol>
        </section>
      ) : (
        <section className="mt-5 rounded-2xl border border-line bg-paper p-8 text-center shadow-soft">
          <h2 className="m-0 text-lg font-semibold">
            {tabs.find((tab) => tab.key === activeTab)?.label ?? "此页面"}尚无记录
          </h2>
          <p className="mx-auto mb-0 mt-2 max-w-lg text-sm leading-6 text-ink-600">
            当前不会用模拟内容填充。后续阶段产生的正式数据会归入同一股票档案，并保留完整版本与来源。
          </p>
        </section>
      )}
    </>
  );
}
