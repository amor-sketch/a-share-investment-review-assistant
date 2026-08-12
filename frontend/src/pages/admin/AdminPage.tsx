import {
  CheckCircle,
  Database,
  Play,
  Robot,
  WarningCircle,
} from "@phosphor-icons/react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import { ApiError, apiRequest } from "../../services/api";
import type {
  DataSourceConfig,
  MarketRule,
  MarketSyncJob,
} from "../../types/admin";

type MarketUsage = { provider: string; month: string; data_cells: number; request_count: number; monthly_quota: number; usage_ratio: string; mode: string; last_requested_at: string | null };

export function AdminPage() {
  const sources = useQuery({
    queryKey: ["admin-data-sources"],
    queryFn: () => apiRequest<DataSourceConfig[]>("/admin/data-sources"),
  });
  const jobs = useQuery({
    queryKey: ["admin-market-jobs"],
    queryFn: () =>
      apiRequest<MarketSyncJob[]>("/admin/market-sync-jobs"),
    refetchInterval: 5_000,
  });
  const rules = useQuery({
    queryKey: ["admin-market-rules"],
    queryFn: () => apiRequest<MarketRule[]>("/admin/market-rules"),
  });
  const usage = useQuery({
    queryKey: ["admin-market-usage"],
    queryFn: () => apiRequest<MarketUsage>("/admin/market-data/usage"),
    refetchInterval: 60_000,
  });

  return (
    <>
      <header className="mb-7">
        <h1 className="m-0 text-2xl font-semibold tracking-tight sm:text-3xl">
          管理后台
        </h1>
        <p className="mt-2 max-w-3xl text-sm leading-6 text-ink-600">
          管理员只能维护实例级数据源、同步任务和交易规则，不能读取或修改用户的判断、计划、成交和复盘。
        </p>
      </header>
      <section>
        <div className="mb-4 flex items-center gap-3">
          <Database size={22} className="text-jade-700" weight="duotone" />
          <h2 className="m-0 text-lg font-semibold">数据源</h2>
        </div>
        <div className="grid gap-4 lg:grid-cols-2">
          {sources.data?.map((source) => (
            <DataSourceCard key={source.id} source={source} />
          ))}
        </div>
        {usage.data && <div className="mt-4 grid gap-px overflow-hidden rounded-xl border border-line bg-line sm:grid-cols-4"><div className="bg-paper p-4"><span className="text-xs text-ink-600">iFinD 本月用量</span><strong className="mt-1 block font-mono text-base">{usage.data.data_cells.toLocaleString("zh-CN")}</strong></div><div className="bg-paper p-4"><span className="text-xs text-ink-600">月度额度</span><strong className="mt-1 block font-mono text-base">{usage.data.monthly_quota.toLocaleString("zh-CN")}</strong></div><div className="bg-paper p-4"><span className="text-xs text-ink-600">使用比例</span><strong className="mt-1 block font-mono text-base">{(Number(usage.data.usage_ratio) * 100).toFixed(1)}%</strong></div><div className="bg-paper p-4"><span className="text-xs text-ink-600">刷新模式</span><strong className="mt-1 block text-sm">{usage.data.mode === "ALL" ? "全部档案 / 60秒" : usage.data.mode === "SLOW" ? "全部档案 / 5分钟" : usage.data.mode === "CORE" ? "持仓与计划 / 5分钟" : "已停止或未启用"}</strong></div></div>}
      </section>

      <section className="mt-8 grid gap-4 xl:grid-cols-[1.2fr_0.8fr]">
        <div className="rounded-2xl border border-line bg-paper p-5 shadow-soft sm:p-6">
          <h2 className="m-0 text-lg font-semibold">市场同步任务</h2>
          <p className="mb-0 mt-1 text-sm text-ink-600">
            任务由后台执行，不会阻塞用户页面；失败原因会保留且不会泄露令牌。
          </p>
          <SyncControls
            enabled={
              sources.data?.some(
                (source) =>
                  source.provider === "TUSHARE" && source.enabled,
              ) ?? false
            }
          />
          <div className="mt-5 space-y-3">
            {!jobs.isLoading && jobs.data?.length === 0 && (
              <p className="rounded-xl bg-canvas p-4 text-sm text-ink-600">
                暂无同步任务。
              </p>
            )}
            {jobs.data?.map((job) => (
              <article key={job.id} className="rounded-xl border border-line p-4">
                <div className="flex items-center justify-between gap-3">
                  <p className="m-0 text-sm font-semibold">
                    {kindLabel[job.kind]}
                  </p>
                  <span className="text-xs font-semibold text-ink-600">
                    {statusLabel[job.status]}
                  </span>
                </div>
                <p className="mb-0 mt-2 text-xs text-ink-600">
                  {new Date(job.created_at).toLocaleString("zh-CN")}
                  {job.start_date
                    ? ` · ${job.start_date} 至 ${job.end_date}`
                    : ""}
                </p>
                {job.error_message && (
                  <p className="mb-0 mt-2 text-sm text-red-700">
                    {job.error_message}
                  </p>
                )}
              </article>
            ))}
          </div>
        </div>
        <div className="rounded-2xl border border-line bg-paper p-5 shadow-soft sm:p-6">
          <h2 className="m-0 text-lg font-semibold">规则版本</h2>
          <p className="mb-0 mt-1 text-sm leading-6 text-ink-600">
            当前收录 {rules.data?.length ?? 0} 个按交易所、板块、证券类型、风险警示、上市阶段和生效日期区分的规则版本。
          </p>
          <div className="mt-5 space-y-3">
            {rules.data?.slice(0, 8).map((rule) => (
              <article key={rule.id} className="rounded-xl bg-canvas p-4 text-sm">
                <p className="m-0 font-semibold">
                  {rule.exchange} · {rule.board} ·{" "}
                  {rule.listing_stage === "INITIAL" ? "上市初期" : "正常阶段"}
                </p>
                <p className="mb-0 mt-1 text-xs text-ink-600">
                  {rule.effective_from} 起 · 涨跌幅{" "}
                  {rule.price_limit_ratio
                    ? `${Number(rule.price_limit_ratio) * 100}%`
                    : "不在本规则中假定"}
                </p>
              </article>
            ))}
          </div>
        </div>
      </section>
    </>
  );
}

function DataSourceCard({ source }: { source: DataSourceConfig }) {
  const queryClient = useQueryClient();
  const [enabled, setEnabled] = useState(source.enabled);
  const [baseUrl, setBaseUrl] = useState(source.base_url ?? "");
  const [model, setModel] = useState(source.model ?? "");
  const [secret, setSecret] = useState("");
  useEffect(() => {
    setEnabled(source.enabled);
    setBaseUrl(source.base_url ?? "");
    setModel(source.model ?? "");
  }, [source]);
  const update = useMutation({
    mutationFn: () =>
      apiRequest<DataSourceConfig>(`/admin/data-sources/${source.id}`, {
        method: "PUT",
        headers: { "If-Match": `"${source.version}"` },
        body: JSON.stringify({
          enabled,
          base_url: baseUrl.trim() || null,
          model: model.trim() || null,
          ...(secret.trim() ? { secret: secret.trim() } : {}),
        }),
      }),
    onSuccess: async () => {
      setSecret("");
      await queryClient.invalidateQueries({
        queryKey: ["admin-data-sources"],
      });
    },
  });
  const test = useMutation({
    mutationFn: () =>
      apiRequest<DataSourceConfig>(
        `/admin/data-sources/${source.id}/test`,
        { method: "POST" },
      ),
    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: ["admin-data-sources"],
      });
    },
  });
  const Icon = source.category === "AI" ? Robot : Database;
  return (
    <article className="rounded-2xl border border-line bg-paper p-5 shadow-soft sm:p-6">
      <div className="flex items-start justify-between gap-3">
        <div className="flex items-center gap-3">
          <Icon size={23} className="text-jade-700" weight="duotone" />
          <div>
            <h3 className="m-0 text-base font-semibold">
              {source.provider === "TUSHARE"
                ? "Tushare 日线与基础数据"
                : source.provider === "IFIND_QUANTAPI"
                  ? "同花顺 iFinD 实时行情"
                  : "OpenAI 兼容 AI 网关"}
            </h3>
            <p className="mb-0 mt-1 text-xs text-ink-600">
              {source.has_secret
                ? `密钥已配置 · ${source.secret_hint}`
                : "尚未配置密钥"}
            </p>
          </div>
        </div>
        {source.health === "ERROR" ? (
          <WarningCircle size={21} className="text-red-700" />
        ) : (
          <CheckCircle
            size={21}
            className={
              source.health === "READY"
                ? "text-jade-700"
                : "text-ink-600"
            }
          />
        )}
      </div>
      <div className="mt-5 grid gap-4">
        <label className="text-sm font-medium">
          接口地址
          <input
            value={baseUrl}
            onChange={(event) => setBaseUrl(event.target.value)}
            className="field mt-2"
          />
        </label>
        {source.category === "AI" && (
          <label className="text-sm font-medium">
            模型
            <input
              value={model}
              onChange={(event) => setModel(event.target.value)}
              className="field mt-2"
              placeholder="由实例管理员选择"
            />
          </label>
        )}
        <label className="text-sm font-medium">
          {source.has_secret ? "替换密钥（留空则不变）" : "访问密钥"}
          <input
            value={secret}
            onChange={(event) => setSecret(event.target.value)}
            type="password"
            autoComplete="new-password"
            className="field mt-2"
          />
        </label>
        <label className="flex min-h-11 items-center gap-3 text-sm font-medium">
          <input
            checked={enabled}
            onChange={(event) => setEnabled(event.target.checked)}
            type="checkbox"
            className="size-4 accent-jade-700"
          />
          启用此数据源
        </label>
      </div>
      {(update.isError || test.isError || source.last_error) && (
        <p className="mt-4 text-sm text-red-700">
          {update.error instanceof ApiError
            ? update.error.message
            : test.error instanceof ApiError
              ? test.error.message
              : source.last_error}
        </p>
      )}
      <div className="mt-5 flex flex-wrap gap-2">
        <button
          type="button"
          disabled={update.isPending}
          onClick={() => update.mutate()}
          className="min-h-10 rounded-lg bg-ink-950 px-4 text-sm font-semibold text-white"
        >
          保存配置
        </button>
        <button
          type="button"
          disabled={test.isPending || !source.has_secret}
          onClick={() => test.mutate()}
          className="min-h-10 rounded-lg border border-line px-4 text-sm font-semibold disabled:opacity-45"
        >
          测试连接
        </button>
      </div>
    </article>
  );
}

function SyncControls({ enabled }: { enabled: boolean }) {
  const queryClient = useQueryClient();
  const today = new Date().toISOString().slice(0, 10);
  const [startDate, setStartDate] = useState(today);
  const [endDate, setEndDate] = useState(today);
  const sync = useMutation({
    mutationFn: ({ kind, benchmark }: { kind: MarketSyncJob["kind"]; benchmark?: boolean }) =>
      apiRequest<MarketSyncJob>("/admin/market-sync-jobs", {
        method: "POST",
        body: JSON.stringify({
          kind,
          ...(kind === "INSTRUMENTS"
            ? {}
            : { start_date: startDate, end_date: endDate }),
          ...(benchmark ? { benchmark_code: "000905.SH" } : {}),
        }),
      }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: ["admin-market-jobs"],
      });
    },
  });
  return (
    <div className="mt-5 rounded-xl bg-canvas p-4">
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="text-xs font-medium text-ink-600">
          开始日期
          <input
            type="date"
            value={startDate}
            onChange={(event) => setStartDate(event.target.value)}
            className="field mt-1"
          />
        </label>
        <label className="text-xs font-medium text-ink-600">
          结束日期
          <input
            type="date"
            value={endDate}
            onChange={(event) => setEndDate(event.target.value)}
            className="field mt-1"
          />
        </label>
      </div>
      <div className="mt-3 flex flex-wrap gap-2">
        {(["INSTRUMENTS", "CALENDAR", "DAILY_BARS"] as const).map(
          (kind) => (
            <button
              key={kind}
              type="button"
              disabled={!enabled || sync.isPending}
              onClick={() => sync.mutate({ kind })}
              className="inline-flex min-h-10 items-center gap-2 rounded-lg border border-line bg-white px-3 text-sm font-semibold disabled:opacity-45"
            >
              <Play size={15} aria-hidden />
              {kindLabel[kind]}
            </button>
          ),
        )}
        <button
          type="button"
          disabled={!enabled || sync.isPending}
          onClick={() => sync.mutate({ kind: "DAILY_BARS", benchmark: true })}
          className="inline-flex min-h-10 items-center gap-2 rounded-lg border border-line bg-white px-3 text-sm font-semibold disabled:opacity-45"
        >
          <Play size={15} aria-hidden />
          中证500日线
        </button>
      </div>
      {sync.isError && (
        <p className="mb-0 mt-3 text-sm text-red-700">
          {sync.error instanceof ApiError
            ? sync.error.message
            : "任务创建失败"}
        </p>
      )}
    </div>
  );
}

const kindLabel = {
  INSTRUMENTS: "证券主数据",
  CALENDAR: "交易日历",
  DAILY_BARS: "A股日线",
} as const;

const statusLabel = {
  PENDING: "等待执行",
  RUNNING: "执行中",
  SUCCEEDED: "已完成",
  FAILED: "失败",
} as const;
