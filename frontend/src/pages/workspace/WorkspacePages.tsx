import {
  ArrowRight,
  Binoculars,
  CalendarCheck,
  CheckCircle,
  Clock,
  Lightning,
  Plus,
} from "@phosphor-icons/react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";

import { ConfirmationDialog } from "../../features/decisions/ConfirmationDialog";
import { apiRequest } from "../../services/api";
import type { PlanTrigger, TodayData } from "../../types/decisions";
function PageHeading({ title, description }: { title: string; description: string }) {
  return (
    <header className="mb-7">
      <h1 className="m-0 text-2xl font-semibold tracking-tight sm:text-3xl">{title}</h1>
      <p className="mt-2 max-w-2xl text-sm leading-6 text-ink-600">{description}</p>
    </header>
  );
}

function EmptyPanel({
  icon: Icon,
  title,
  description,
  action,
}: {
  icon: typeof Binoculars;
  title: string;
  description: string;
  action?: string;
}) {
  return (
    <section className="rounded-2xl border border-line bg-paper px-5 py-10 text-center shadow-soft sm:px-10">
      <Icon className="mx-auto text-jade-700" size={34} weight="duotone" aria-hidden />
      <h2 className="mb-0 mt-4 text-lg font-semibold">{title}</h2>
      <p className="mx-auto mb-0 mt-2 max-w-lg text-sm leading-6 text-ink-600">{description}</p>
      {action && (
        <button disabled className="mt-6 min-h-11 rounded-lg bg-jade-100 px-4 text-sm font-semibold text-jade-700 opacity-70">
          <Plus className="mr-2 inline" size={17} aria-hidden />
          {action}
        </button>
      )}
    </section>
  );
}

export function TodayPage() {
  const queryClient = useQueryClient();
  const [selectedTrigger, setSelectedTrigger] = useState<PlanTrigger | null>(null);
  const today = useQuery({
    queryKey: ["today"],
    queryFn: () => apiRequest<TodayData>("/today"),
  });
  const completeTask = useMutation({
    mutationFn: (taskId: string) =>
      apiRequest(`/review-tasks/${taskId}/complete`, { method: "POST" }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["today"] });
    },
  });
  const taskCount =
    (today.data?.review_tasks.length ?? 0) +
    (today.data?.open_triggers.length ?? 0) +
    (today.data?.expiring_plans.length ?? 0) +
    (today.data?.pending_investment_reviews.length ?? 0);

  return (
    <>
      <PageHeading title="今日" description="这里只保留需要你判断或确认的事项；没有任务时，不用为了活跃而操作。" />
      <div className="grid gap-4 xl:grid-cols-[1.35fr_0.65fr]">
        <section className="rounded-2xl border border-line bg-paper p-5 shadow-soft sm:p-6">
          <div className="flex items-center justify-between">
            <div>
              <p className="m-0 text-sm font-medium text-ink-600">今日待处理</p>
              <h2 className="mb-0 mt-1 text-xl font-semibold">
                {today.isLoading
                  ? "正在整理任务"
                  : taskCount
                    ? `${taskCount} 项需要处理`
                    : "没有待处理事项"}
              </h2>
            </div>
            <CheckCircle size={30} className="text-jade-700" weight="duotone" aria-hidden />
          </div>
          {today.isError && (
            <p className="mb-0 mt-6 border-t border-line pt-5 text-sm text-red-700">
              今日事项加载失败，请刷新页面重试。
            </p>
          )}
          {!today.isLoading && !today.isError && taskCount === 0 && (
            <p className="mb-0 mt-8 border-t border-line pt-5 text-sm leading-6 text-ink-600">
              没有到期复核，也没有等待行动前确认的计划。保持耐心也是投资流程的一部分。
            </p>
          )}
        </section>
        <section className="rounded-2xl bg-ink-950 p-5 text-white sm:p-6">
          <p className="m-0 text-sm text-white/65">组合摘要</p>
          <p className="mb-0 mt-2 text-2xl font-semibold">尚未建立账户</p>
          <Link to="/portfolio" className="mt-8 inline-flex min-h-11 items-center gap-2 text-sm font-semibold text-white">
            查看组合准备情况 <ArrowRight size={17} aria-hidden />
          </Link>
        </section>
      </div>

      {(today.data?.open_triggers.length ?? 0) > 0 && (
        <section className="mt-4 rounded-2xl border border-amber-200 bg-amber-100/55 p-5 sm:p-6">
          <div className="flex items-center gap-3">
            <Lightning size={22} className="text-ink-950" weight="duotone" aria-hidden />
            <h2 className="m-0 text-lg font-semibold">等待行动前确认</h2>
          </div>
          <div className="mt-4 space-y-3">
            {today.data?.open_triggers.map((trigger) => (
              <article key={trigger.id} className="flex flex-col justify-between gap-4 rounded-xl border border-amber-200 bg-paper p-4 sm:flex-row sm:items-center">
                <div>
                  <p className="m-0 text-sm font-semibold">
                    {trigger.instrument.name} · {trigger.plan_version.action === "BUY" ? "计划买入" : "计划卖出"}
                  </p>
                  <p className="mb-0 mt-1 text-xs text-ink-600">
                    计划 v{trigger.plan_version.version_no}
                    {trigger.observed_price ? ` · 观察价格 ${trigger.observed_price} 元` : ""}
                  </p>
                </div>
                <button type="button" onClick={() => setSelectedTrigger(trigger)} className="min-h-10 rounded-lg bg-ink-950 px-4 text-sm font-semibold text-white">
                  开始确认
                </button>
              </article>
            ))}
          </div>
        </section>
      )}

      {(today.data?.review_tasks.length ?? 0) > 0 && (
        <section className="mt-4 rounded-2xl border border-line bg-paper p-5 sm:p-6">
          <div className="flex items-center gap-3">
            <Clock size={22} className="text-jade-700" weight="duotone" aria-hidden />
            <h2 className="m-0 text-lg font-semibold">判断复核</h2>
          </div>
          <div className="mt-4 divide-y divide-line">
            {today.data?.review_tasks.map((task) => (
              <article key={task.id} className="flex flex-col justify-between gap-4 py-4 first:pt-0 last:pb-0 sm:flex-row sm:items-center">
                <div>
                  <Link to={`/stocks/${task.instrument_id}?tab=judgment`} className="text-sm font-semibold text-ink-950">
                    {task.instrument.name}
                  </Link>
                  <p className="mb-0 mt-1 text-xs text-ink-600">
                    计划复核：{new Date(task.due_at).toLocaleString("zh-CN")}
                  </p>
                </div>
                <button
                  type="button"
                  disabled={completeTask.isPending}
                  onClick={() => completeTask.mutate(task.id)}
                  className="min-h-10 rounded-lg border border-line bg-white px-4 text-sm font-semibold text-ink-600"
                >
                  标记已复核
                </button>
              </article>
            ))}
          </div>
        </section>
      )}

      {(today.data?.expiring_plans.length ?? 0) > 0 && (
        <section className="mt-4 rounded-2xl border border-line bg-paper p-5 sm:p-6">
          <div className="flex items-center gap-3">
            <Clock size={22} className="text-ink-600" weight="duotone" aria-hidden />
            <h2 className="m-0 text-lg font-semibold">即将失效的计划</h2>
          </div>
          <div className="mt-4 divide-y divide-line">
            {today.data?.expiring_plans.map((plan) => (
              <article key={plan.id} className="flex flex-col justify-between gap-4 py-4 first:pt-0 last:pb-0 sm:flex-row sm:items-center">
                <div>
                  <p className="m-0 text-sm font-semibold">
                    {plan.current.action === "BUY" ? "买入计划" : "卖出计划"} · v{plan.current_version}
                  </p>
                  <p className="mb-0 mt-1 text-xs text-ink-600">
                    失效时间：{new Date(plan.current.valid_until).toLocaleString("zh-CN")}
                  </p>
                </div>
                <Link to={`/stocks/${plan.instrument_id}?tab=plan`} className="inline-flex min-h-10 items-center justify-center rounded-lg border border-line bg-white px-4 text-sm font-semibold text-ink-600">
                  查看计划
                </Link>
              </article>
            ))}
          </div>
        </section>
      )}

      {(today.data?.pending_investment_reviews.length ?? 0) > 0 && (
        <section className="mt-4 rounded-2xl border border-jade-200 bg-jade-100/40 p-5 sm:p-6">
          <div className="flex items-center gap-3">
            <CalendarCheck size={22} className="text-jade-700" weight="duotone" aria-hidden />
            <h2 className="m-0 text-lg font-semibold">等待投资复盘</h2>
          </div>
          <div className="mt-4 divide-y divide-jade-200">
            {today.data?.pending_investment_reviews.map((cycle) => (
              <article key={cycle.id} className="flex flex-col justify-between gap-4 py-4 first:pt-0 last:pb-0 sm:flex-row sm:items-center">
                <div>
                  <p className="m-0 text-sm font-semibold">{cycle.instrument.name} · 第 {cycle.cycle_no} 次投资</p>
                  <p className="mb-0 mt-1 text-xs text-ink-600">已于 {new Date(cycle.closed_at).toLocaleDateString("zh-CN")} 清仓</p>
                </div>
                <Link to={`/review/investments/${cycle.id}`} className="inline-flex min-h-10 items-center justify-center rounded-lg bg-jade-700 px-4 text-sm font-semibold text-white">
                  开始复盘
                </Link>
              </article>
            ))}
          </div>
        </section>
      )}

      <section className="mt-4 rounded-2xl border border-line bg-paper p-5 sm:p-6">
        <div className="flex items-center gap-3">
          <Clock size={22} className="text-jade-700" weight="duotone" aria-hidden />
          <h2 className="m-0 text-lg font-semibold">工作原则</h2>
        </div>
        <p className="mb-0 mt-4 text-sm leading-6 text-ink-600">
          判断发布后保留原文，计划修改后保留旧版本；行动前确认只代表允许继续，不代表已经成交。
        </p>
      </section>
      {selectedTrigger && (
        <ConfirmationDialog
          trigger={selectedTrigger}
          onClose={() => setSelectedTrigger(null)}
        />
      )}
    </>
  );
}

export function WatchlistPage() {
  return (
    <>
      <PageHeading title="自选" description="一只股票只有一份档案，判断、计划、持仓和历史都从这里进入。" />
      <EmptyPanel icon={Binoculars} title="自选列表还是空的" description="阶段2将支持沪深股票和场内ETF搜索、标签、状态以及统一股票详情页。" action="添加第一只股票" />
    </>
  );
}

export function SimplePage({ title, description }: { title: string; description: string }) {
  return (
    <>
      <PageHeading title={title} description={description} />
      <EmptyPanel icon={CalendarCheck} title="此功能将在对应阶段开放" description="基础账号与导航已就绪，后续能力会按建设蓝图逐阶段接入。" />
    </>
  );
}
