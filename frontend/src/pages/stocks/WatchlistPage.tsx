import {
  Binoculars,
  Plus,
  SlidersHorizontal,
  Trash,
  X,
} from "@phosphor-icons/react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";

import { StockSearch } from "../../features/stocks/StockSearch";
import { ApiError, apiRequest } from "../../services/api";
import type { Instrument, WatchlistItem, WatchStatus } from "../../types/market";

const statusLabel: Record<WatchStatus, string> = {
  WATCHING: "持续观察",
  RESEARCHING: "正在研究",
  READY: "等待行动",
  PAUSED: "暂时搁置",
};

export function WatchlistPage() {
  const queryClient = useQueryClient();
  const [showAdd, setShowAdd] = useState(false);
  const [filter, setFilter] = useState<WatchStatus | "ALL">("ALL");
  const [message, setMessage] = useState("");

  const watchlist = useQuery({
    queryKey: ["watchlist"],
    queryFn: () => apiRequest<WatchlistItem[]>("/watchlist"),
  });

  const addItem = useMutation({
    mutationFn: (instrument: Instrument) =>
      apiRequest<WatchlistItem>("/watchlist", {
        method: "POST",
        body: JSON.stringify({ instrument_id: instrument.id }),
      }),
    onSuccess: async () => {
      setShowAdd(false);
      setMessage("");
      await queryClient.invalidateQueries({ queryKey: ["watchlist"] });
    },
    onError: (error) => {
      setMessage(error instanceof ApiError ? error.message : "添加失败，请稍后重试");
    },
  });

  const updateItem = useMutation({
    mutationFn: ({
      item,
      status,
    }: {
      item: WatchlistItem;
      status: WatchStatus;
    }) =>
      apiRequest<WatchlistItem>(`/watchlist/${item.id}`, {
        method: "PATCH",
        headers: { "If-Match": `"${item.version}"` },
        body: JSON.stringify({ status }),
      }),
    onSuccess: async () => {
      setMessage("");
      await queryClient.invalidateQueries({ queryKey: ["watchlist"] });
    },
    onError: (error) => {
      setMessage(error instanceof ApiError ? error.message : "更新失败，请刷新后重试");
    },
  });

  const removeItem = useMutation({
    mutationFn: (item: WatchlistItem) =>
      apiRequest<void>(`/watchlist/${item.id}`, {
        method: "DELETE",
        headers: { "If-Match": `"${item.version}"` },
      }),
    onSuccess: async () => {
      setMessage("");
      await queryClient.invalidateQueries({ queryKey: ["watchlist"] });
    },
    onError: (error) => {
      setMessage(error instanceof ApiError ? error.message : "移除失败，请刷新后重试");
    },
  });

  const visibleItems = (watchlist.data ?? []).filter(
    (item) => filter === "ALL" || item.status === filter,
  );

  return (
    <>
      <header className="mb-6 flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <h1 className="m-0 text-2xl font-semibold tracking-tight sm:text-3xl">自选</h1>
          <p className="mb-0 mt-2 max-w-2xl text-sm leading-6 text-ink-600">
            先收集，再判断。每只股票只有一份档案，后续计划、持仓和复盘都从这里进入。
          </p>
        </div>
        <button
          type="button"
          onClick={() => {
            setMessage("");
            setShowAdd(true);
          }}
          className="inline-flex min-h-11 items-center justify-center gap-2 rounded-lg bg-jade-700 px-4 text-sm font-semibold text-white hover:bg-jade-600"
        >
          <Plus size={17} weight="bold" aria-hidden />
          添加股票
        </button>
      </header>

      {message && (
        <p role="alert" className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
          {message}
        </p>
      )}

      {(watchlist.data?.length ?? 0) > 0 && (
        <div className="mb-4 flex items-center gap-2 overflow-x-auto pb-1" aria-label="按状态筛选">
          <SlidersHorizontal size={18} className="shrink-0 text-ink-600" aria-hidden />
          {(["ALL", "WATCHING", "RESEARCHING", "READY", "PAUSED"] as const).map(
            (status) => (
              <button
                key={status}
                type="button"
                onClick={() => setFilter(status)}
                className={`min-h-9 shrink-0 rounded-full px-3 text-xs font-semibold ${
                  filter === status
                    ? "bg-ink-950 text-white"
                    : "border border-line bg-paper text-ink-600"
                }`}
              >
                {status === "ALL" ? "全部" : statusLabel[status]}
              </button>
            ),
          )}
        </div>
      )}

      {watchlist.isLoading && (
        <section className="rounded-2xl border border-line bg-paper p-6 text-sm text-ink-600">
          正在读取自选列表…
        </section>
      )}
      {watchlist.isError && (
        <section className="rounded-2xl border border-red-200 bg-red-50 p-6 text-sm text-red-800">
          自选列表加载失败，请刷新页面重试。
        </section>
      )}
      {!watchlist.isLoading && !watchlist.isError && watchlist.data?.length === 0 && (
        <section className="rounded-2xl border border-line bg-paper px-5 py-10 text-center shadow-soft sm:px-10">
          <Binoculars className="mx-auto text-jade-700" size={34} weight="duotone" aria-hidden />
          <h2 className="mb-0 mt-4 text-lg font-semibold">建立你的第一份观察清单</h2>
          <p className="mx-auto mb-0 mt-2 max-w-lg text-sm leading-6 text-ink-600">
            支持股票代码、中文名称和拼音搜索。加入自选不代表买入，只是把研究对象放到一个可追踪的位置。
          </p>
          <button
            type="button"
            onClick={() => setShowAdd(true)}
            className="mt-6 min-h-11 rounded-lg bg-jade-700 px-4 text-sm font-semibold text-white"
          >
            添加第一只股票
          </button>
        </section>
      )}

      {visibleItems.length > 0 && (
        <div className="grid gap-3 lg:grid-cols-2">
          {visibleItems.map((item) => (
            <article key={item.id} className="rounded-2xl border border-line bg-paper p-5 shadow-soft">
              <div className="flex items-start justify-between gap-4">
                <Link to={`/stocks/${item.instrument.id}`} className="min-w-0 text-inherit no-underline">
                  <h2 className="m-0 truncate text-lg font-semibold">{item.instrument.name}</h2>
                  <p className="mb-0 mt-1 text-xs text-ink-600">
                    {item.instrument.canonical_code} ·{" "}
                    {item.instrument.security_type === "ETF" ? "场内ETF" : "A股"}
                  </p>
                </Link>
                <button
                  type="button"
                  aria-label={`从自选移除${item.instrument.name}`}
                  onClick={() => {
                    if (window.confirm(`确认从自选移除“${item.instrument.name}”？`)) {
                      removeItem.mutate(item);
                    }
                  }}
                  className="grid h-10 w-10 shrink-0 place-items-center rounded-lg text-ink-600 hover:bg-red-50 hover:text-red-700"
                >
                  <Trash size={18} aria-hidden />
                </button>
              </div>
              <div className="mt-5 flex items-center justify-between gap-3 border-t border-line pt-4">
                <label className="text-xs text-ink-600" htmlFor={`status-${item.id}`}>
                  研究状态
                </label>
                <select
                  id={`status-${item.id}`}
                  value={item.status}
                  disabled={updateItem.isPending}
                  onChange={(event) =>
                    updateItem.mutate({
                      item,
                      status: event.target.value as WatchStatus,
                    })
                  }
                  className="min-h-10 rounded-lg border border-line bg-white px-3 text-sm"
                >
                  {Object.entries(statusLabel).map(([value, label]) => (
                    <option key={value} value={value}>{label}</option>
                  ))}
                </select>
              </div>
            </article>
          ))}
        </div>
      )}

      {watchlist.data && watchlist.data.length > 0 && visibleItems.length === 0 && (
        <p className="rounded-2xl border border-line bg-paper p-8 text-center text-sm text-ink-600">
          当前筛选条件下没有股票。
        </p>
      )}

      {showAdd && (
        <div className="fixed inset-0 z-50 grid place-items-start bg-ink-950/45 px-4 pt-[12vh]" role="presentation">
          <section
            role="dialog"
            aria-modal="true"
            aria-labelledby="add-stock-title"
            className="mx-auto w-full max-w-xl rounded-2xl bg-paper p-5 shadow-2xl sm:p-6"
          >
            <div className="mb-5 flex items-start justify-between gap-4">
              <div>
                <h2 id="add-stock-title" className="m-0 text-xl font-semibold">添加到自选</h2>
                <p className="mb-0 mt-1 text-sm text-ink-600">输入代码、名称或拼音，选择唯一证券档案。</p>
              </div>
              <button
                type="button"
                aria-label="关闭"
                onClick={() => setShowAdd(false)}
                className="grid h-10 w-10 place-items-center rounded-lg text-ink-600 hover:bg-canvas"
              >
                <X size={20} aria-hidden />
              </button>
            </div>
            <StockSearch
              autoFocus
              onSelect={(instrument) => addItem.mutate(instrument)}
            />
            {addItem.isPending && <p className="mb-0 mt-3 text-sm text-ink-600">正在添加…</p>}
            {message && <p role="alert" className="mb-0 mt-3 text-sm text-red-700">{message}</p>}
          </section>
        </div>
      )}
    </>
  );
}
