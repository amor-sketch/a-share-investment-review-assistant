import {
  ArrowClockwise,
  Lightning,
  NotePencil,
  Plus,
  X,
} from "@phosphor-icons/react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { ApiError, apiRequest } from "../../services/api";
import type {
  ActionPlan,
  PlanAction,
  PlanTrigger,
  TriggerKind,
} from "../../types/decisions";
import { ConfirmationDialog } from "./ConfirmationDialog";

interface PlanForm {
  action: PlanAction;
  trigger_kind: TriggerKind;
  trigger_price: string;
  planned_quantity: string;
  rationale: string;
  preconditions: string;
  risk_controls: string;
  valid_until: string;
  change_reason: string;
}

function defaultExpiry(): string {
  const date = new Date(Date.now() + 30 * 24 * 60 * 60 * 1000);
  const local = new Date(date.getTime() - date.getTimezoneOffset() * 60_000);
  return local.toISOString().slice(0, 16);
}

function emptyPlan(): PlanForm {
  return {
    action: "BUY",
    trigger_kind: "PRICE_AT_OR_BELOW",
    trigger_price: "",
    planned_quantity: "",
    rationale: "",
    preconditions: "",
    risk_controls: "",
    valid_until: defaultExpiry(),
    change_reason: "",
  };
}

function formFromPlan(plan: ActionPlan): PlanForm {
  const expiry = new Date(plan.current.valid_until);
  const local = new Date(expiry.getTime() - expiry.getTimezoneOffset() * 60_000);
  return {
    action: plan.current.action,
    trigger_kind: plan.current.trigger_kind,
    trigger_price: plan.current.trigger_price ?? "",
    planned_quantity: plan.current.planned_quantity ?? "",
    rationale: plan.current.rationale,
    preconditions: plan.current.preconditions,
    risk_controls: plan.current.risk_controls,
    valid_until: local.toISOString().slice(0, 16),
    change_reason: "",
  };
}

function payloadFromForm(form: PlanForm) {
  return {
    action: form.action,
    trigger_kind: form.trigger_kind,
    trigger_price:
      form.trigger_kind === "MANUAL" ? null : form.trigger_price || null,
    planned_quantity: form.planned_quantity || null,
    rationale: form.rationale,
    preconditions: form.preconditions,
    risk_controls: form.risk_controls,
    valid_from: new Date().toISOString(),
    valid_until: new Date(form.valid_until).toISOString(),
    change_reason: form.change_reason.trim() || null,
  };
}

function formatDecimal(value: string | null): string {
  if (!value) return "";
  return value.includes(".")
    ? value.replace(/0+$/, "").replace(/\.$/, "")
    : value;
}

const statusLabel = {
  ACTIVE: "生效中",
  TRIGGERED: "待确认/待成交",
  EXPIRED: "已过期",
  CANCELLED: "已取消",
} as const;

const triggerLabel = {
  MANUAL: "手工判断触发",
  PRICE_AT_OR_BELOW: "价格不高于",
  PRICE_AT_OR_ABOVE: "价格不低于",
} as const;

export function PlansPanel({
  instrumentId,
}: {
  instrumentId: string;
}) {
  const queryClient = useQueryClient();
  const [editing, setEditing] = useState<ActionPlan | "new" | null>(null);
  const [form, setForm] = useState<PlanForm>(emptyPlan);
  const [trigger, setTrigger] = useState<PlanTrigger | null>(null);
  const [triggeringPlan, setTriggeringPlan] = useState<ActionPlan | null>(null);
  const [observedPrice, setObservedPrice] = useState("");

  const plans = useQuery({
    queryKey: ["plans", instrumentId],
    queryFn: () =>
      apiRequest<ActionPlan[]>(`/stocks/${instrumentId}/plans`),
  });

  const save = useMutation({
    mutationFn: () => {
      const body = JSON.stringify(payloadFromForm(form));
      if (editing === "new") {
        return apiRequest<ActionPlan>(`/stocks/${instrumentId}/plans`, {
          method: "POST",
          headers: { "Idempotency-Key": crypto.randomUUID() },
          body,
        });
      }
      if (!editing) throw new Error("没有正在编辑的计划");
      return apiRequest<ActionPlan>(`/plans/${editing.id}`, {
        method: "PUT",
        headers: {
          "If-Match": `"${editing.current_version}"`,
          "Idempotency-Key": crypto.randomUUID(),
        },
        body,
      });
    },
    onSuccess: async () => {
      setEditing(null);
      setForm(emptyPlan());
      await queryClient.invalidateQueries({ queryKey: ["plans", instrumentId] });
    },
  });

  const triggerPlan = useMutation({
    mutationFn: ({
      plan,
      observedPrice,
    }: {
      plan: ActionPlan;
      observedPrice: string | null;
    }) =>
      apiRequest<PlanTrigger>(`/plans/${plan.id}/trigger`, {
        method: "POST",
        headers: { "Idempotency-Key": crypto.randomUUID() },
        body: JSON.stringify({ observed_price: observedPrice }),
      }),
    onSuccess: async (result) => {
      setTriggeringPlan(null);
      setObservedPrice("");
      setTrigger(result);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["plans", instrumentId] }),
        queryClient.invalidateQueries({ queryKey: ["today"] }),
      ]);
    },
  });

  function beginTrigger(plan: ActionPlan) {
    if (plan.current.trigger_kind === "MANUAL") {
      triggerPlan.mutate({ plan, observedPrice: null });
      return;
    }
    setObservedPrice("");
    setTriggeringPlan(plan);
  }

  return (
    <>
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-start">
        <div>
          <h2 className="m-0 text-lg font-semibold">行动计划</h2>
          <p className="mb-0 mt-1 text-sm leading-6 text-ink-600">
            计划先于行动。修改会产生新版本，触发和确认都不会冒充真实成交。
          </p>
        </div>
        <button
          type="button"
          onClick={() => {
            setForm(emptyPlan());
            setEditing("new");
          }}
          className="inline-flex min-h-11 items-center justify-center gap-2 rounded-lg bg-jade-700 px-4 text-sm font-semibold text-white"
        >
          <Plus size={17} weight="bold" aria-hidden />
          新建计划
        </button>
      </div>

      {(save.isError || triggerPlan.isError) && (
        <p role="alert" className="mt-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
          {(save.error instanceof ApiError && save.error.message) ||
            (triggerPlan.error instanceof ApiError && triggerPlan.error.message) ||
            "操作失败，请稍后重试。"}
        </p>
      )}

      {plans.isLoading && <p className="mt-6 text-sm text-ink-600">正在读取行动计划…</p>}
      {plans.isError && <p className="mt-6 text-sm text-red-700">行动计划加载失败。</p>}
      {!plans.isLoading && !plans.data?.length && (
        <section className="mt-5 rounded-2xl border border-line bg-paper p-8 text-center shadow-soft">
          <Lightning className="mx-auto text-jade-700" size={32} weight="duotone" aria-hidden />
          <h3 className="mb-0 mt-4 text-lg font-semibold">还没有行动计划</h3>
          <p className="mx-auto mb-0 mt-2 max-w-lg text-sm leading-6 text-ink-600">
            先写清触发条件、行动数量、前置条件和风险控制，再等待条件出现。
          </p>
        </section>
      )}

      <div className="mt-5 space-y-4">
        {plans.data?.map((plan) => (
          <article key={plan.id} className="rounded-2xl border border-line bg-paper p-5 shadow-soft sm:p-6">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h3 className="m-0 text-lg font-semibold">
                    {plan.current.action === "BUY" ? "买入计划" : "卖出计划"}
                  </h3>
                  <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${
                    plan.status === "ACTIVE"
                      ? "bg-jade-100 text-jade-700"
                      : "bg-canvas text-ink-600"
                  }`}>
                    {statusLabel[plan.status]}
                  </span>
                  <span className="text-xs text-ink-600">v{plan.current_version}</span>
                </div>
                <p className="mb-0 mt-2 text-sm font-medium">
                  {triggerLabel[plan.current.trigger_kind]}
                  {plan.current.trigger_price ? ` ${formatDecimal(plan.current.trigger_price)} 元` : ""}
                  {plan.current.planned_quantity ? ` · ${formatDecimal(plan.current.planned_quantity)} 股/份` : ""}
                </p>
                <p className="mb-0 mt-2 max-w-3xl text-sm leading-6 text-ink-600">
                  {plan.current.rationale}
                </p>
              </div>
              {plan.status === "ACTIVE" && (
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      setForm(formFromPlan(plan));
                      setEditing(plan);
                    }}
                    className="inline-flex min-h-10 items-center gap-2 rounded-lg border border-line bg-white px-3 text-sm font-semibold text-ink-600"
                  >
                    <NotePencil size={17} aria-hidden />
                    修改
                  </button>
                  <button
                    type="button"
                    disabled={triggerPlan.isPending}
                    onClick={() => beginTrigger(plan)}
                    className="inline-flex min-h-10 items-center gap-2 rounded-lg bg-ink-950 px-3 text-sm font-semibold text-white"
                  >
                    <Lightning size={17} aria-hidden />
                    检查触发
                  </button>
                </div>
              )}
            </div>
            <div className="mt-5 grid gap-4 border-t border-line pt-4 text-sm sm:grid-cols-3">
              <div><p className="m-0 text-xs text-ink-600">前置条件</p><p className="mb-0 mt-1 leading-6">{plan.current.preconditions}</p></div>
              <div><p className="m-0 text-xs text-ink-600">风险控制</p><p className="mb-0 mt-1 leading-6">{plan.current.risk_controls}</p></div>
              <div><p className="m-0 text-xs text-ink-600">有效期至</p><p className="mb-0 mt-1 leading-6">{new Date(plan.current.valid_until).toLocaleString("zh-CN")}</p></div>
            </div>
            {plan.versions.length > 1 && (
              <details className="mt-4 rounded-xl bg-canvas p-4">
                <summary className="cursor-pointer text-sm font-semibold">
                  查看 {plan.versions.length} 个计划版本
                </summary>
                <ol className="mb-0 mt-3 space-y-2 pl-5 text-xs leading-5 text-ink-600">
                  {plan.versions.map((version) => (
                    <li key={version.id}>
                      v{version.version_no} · {version.status}
                      {version.change_reason ? ` · ${version.change_reason}` : ""}
                    </li>
                  ))}
                </ol>
              </details>
            )}
          </article>
        ))}
      </div>

      {editing && (
        <PlanEditor
          form={form}
          isRevision={editing !== "new"}
          isSaving={save.isPending}
          onChange={setForm}
          onClose={() => setEditing(null)}
          onSave={() => save.mutate()}
        />
      )}
      {triggeringPlan && (
        <div className="fixed inset-0 z-50 grid place-items-start bg-ink-950/50 px-4 py-[12vh]">
          <section
            role="dialog"
            aria-modal="true"
            aria-labelledby="trigger-price-title"
            className="mx-auto w-full max-w-md rounded-2xl bg-paper p-5 shadow-2xl sm:p-6"
          >
            <div className="flex items-start justify-between gap-4">
              <div>
                <h2 id="trigger-price-title" className="m-0 text-xl font-semibold">
                  检查价格条件
                </h2>
                <p className="mb-0 mt-1 text-sm text-ink-600">
                  {triggerLabel[triggeringPlan.current.trigger_kind]}{" "}
                  {formatDecimal(triggeringPlan.current.trigger_price)} 元
                </p>
              </div>
              <button
                type="button"
                aria-label="关闭"
                onClick={() => setTriggeringPlan(null)}
                className="grid h-10 w-10 place-items-center rounded-lg text-ink-600 hover:bg-canvas"
              >
                <X size={20} aria-hidden />
              </button>
            </div>
            <label className="mt-5 block text-sm font-medium">
              当前观察价格（元）
              <input
                autoFocus
                type="number"
                min="0"
                step="0.001"
                value={observedPrice}
                onChange={(event) => setObservedPrice(event.target.value)}
                className="field mt-2"
              />
            </label>
            <p className="mb-0 mt-3 text-xs leading-5 text-ink-600">
              这里只检查计划条件，不获取实时行情，也不会执行交易。
            </p>
            <div className="mt-6 flex justify-end gap-3">
              <button
                type="button"
                onClick={() => setTriggeringPlan(null)}
                className="min-h-11 rounded-lg border border-line bg-white px-4 text-sm font-semibold text-ink-600"
              >
                取消
              </button>
              <button
                type="button"
                disabled={!observedPrice || triggerPlan.isPending}
                onClick={() =>
                  triggerPlan.mutate({
                    plan: triggeringPlan,
                    observedPrice,
                  })
                }
                className="min-h-11 rounded-lg bg-ink-950 px-4 text-sm font-semibold text-white disabled:opacity-45"
              >
                检查并触发
              </button>
            </div>
          </section>
        </div>
      )}
      {trigger && (
        <ConfirmationDialog trigger={trigger} onClose={() => setTrigger(null)} />
      )}
    </>
  );
}

function PlanEditor({
  form,
  isRevision,
  isSaving,
  onChange,
  onClose,
  onSave,
}: {
  form: PlanForm;
  isRevision: boolean;
  isSaving: boolean;
  onChange: (form: PlanForm) => void;
  onClose: () => void;
  onSave: () => void;
}) {
  function update<K extends keyof PlanForm>(key: K, value: PlanForm[K]) {
    onChange({ ...form, [key]: value });
  }
  const complete =
    form.rationale.trim() &&
    form.preconditions.trim() &&
    form.risk_controls.trim() &&
    form.valid_until &&
    (form.trigger_kind === "MANUAL" || form.trigger_price) &&
    (!isRevision || form.change_reason.trim());

  return (
    <div className="fixed inset-0 z-50 overflow-y-auto bg-ink-950/50 px-4 py-[6vh]">
      <section role="dialog" aria-modal="true" aria-labelledby="plan-editor-title" className="mx-auto w-full max-w-2xl rounded-2xl bg-paper p-5 shadow-2xl sm:p-6">
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2 id="plan-editor-title" className="m-0 text-xl font-semibold">
              {isRevision ? "修改行动计划" : "新建行动计划"}
            </h2>
            <p className="mb-0 mt-1 text-sm text-ink-600">
              {isRevision ? "原版本会失效但仍可回溯。" : "这不是下单，也不会改变账户。"}
            </p>
          </div>
          <button type="button" aria-label="关闭" onClick={onClose} className="grid h-10 w-10 place-items-center rounded-lg text-ink-600 hover:bg-canvas"><X size={20} /></button>
        </div>
        <div className="mt-6 grid gap-5 sm:grid-cols-2">
          <label className="text-sm font-medium">行动方向
            <select value={form.action} onChange={(e) => update("action", e.target.value as PlanAction)} className="field mt-2">
              <option value="BUY">计划买入</option><option value="SELL">计划卖出</option>
            </select>
          </label>
          <label className="text-sm font-medium">触发方式
            <select value={form.trigger_kind} onChange={(e) => update("trigger_kind", e.target.value as TriggerKind)} className="field mt-2">
              <option value="PRICE_AT_OR_BELOW">价格不高于</option>
              <option value="PRICE_AT_OR_ABOVE">价格不低于</option>
              <option value="MANUAL">手工判断触发</option>
            </select>
          </label>
          {form.trigger_kind !== "MANUAL" && (
            <label className="text-sm font-medium">触发价格（元）
              <input type="number" min="0" step="0.001" value={form.trigger_price} onChange={(e) => update("trigger_price", e.target.value)} className="field mt-2" />
            </label>
          )}
          <label className="text-sm font-medium">计划数量（选填）
            <input type="number" min="0" step="1" value={form.planned_quantity} onChange={(e) => update("planned_quantity", e.target.value)} className="field mt-2" />
          </label>
          <label className="text-sm font-medium sm:col-span-2">计划理由
            <textarea rows={3} value={form.rationale} onChange={(e) => update("rationale", e.target.value)} className="field mt-2 resize-y" />
          </label>
          <label className="text-sm font-medium">行动前置条件
            <textarea rows={3} value={form.preconditions} onChange={(e) => update("preconditions", e.target.value)} className="field mt-2 resize-y" />
          </label>
          <label className="text-sm font-medium">风险控制
            <textarea rows={3} value={form.risk_controls} onChange={(e) => update("risk_controls", e.target.value)} className="field mt-2 resize-y" />
          </label>
          <label className="text-sm font-medium">计划失效时间
            <input type="datetime-local" value={form.valid_until} onChange={(e) => update("valid_until", e.target.value)} className="field mt-2" />
          </label>
          {isRevision && (
            <label className="text-sm font-medium">修改原因
              <input value={form.change_reason} onChange={(e) => update("change_reason", e.target.value)} className="field mt-2" placeholder="必填" />
            </label>
          )}
        </div>
        <div className="mt-6 flex justify-end gap-3">
          <button type="button" onClick={onClose} className="min-h-11 rounded-lg border border-line bg-white px-4 text-sm font-semibold text-ink-600">取消</button>
          <button type="button" disabled={!complete || isSaving} onClick={onSave} className="inline-flex min-h-11 items-center gap-2 rounded-lg bg-jade-700 px-5 text-sm font-semibold text-white disabled:opacity-45">
            <ArrowClockwise size={17} aria-hidden />
            {isSaving ? "正在保存" : isRevision ? "生成新版本" : "保存计划"}
          </button>
        </div>
      </section>
    </div>
  );
}
