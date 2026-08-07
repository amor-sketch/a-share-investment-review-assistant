import { ShieldCheck, X } from "@phosphor-icons/react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { ApiError, apiRequest } from "../../services/api";
import type { PlanTrigger } from "../../types/decisions";

const checks = [
  ["plan_still_valid", "原计划的理由和触发条件仍然成立"],
  ["no_material_change", "没有发现计划制定后出现的重大不利变化"],
  ["risk_within_limit", "数量和潜在损失仍在自己的承受范围内"],
  ["understands_not_trade", "我理解这次确认不代表已经成交"],
] as const;

function formatDecimal(value: string | null): string {
  if (!value) return "";
  return value.includes(".")
    ? value.replace(/0+$/, "").replace(/\.$/, "")
    : value;
}

export function ConfirmationDialog({
  trigger,
  onClose,
}: {
  trigger: PlanTrigger;
  onClose: () => void;
}) {
  const queryClient = useQueryClient();
  const [checked, setChecked] = useState<Record<string, boolean>>({});
  const [note, setNote] = useState("");

  const confirm = useMutation({
    mutationFn: (decision: "PROCEED" | "SKIP") =>
      apiRequest(`/plan-triggers/${trigger.id}/confirm`, {
        method: "POST",
        headers: { "Idempotency-Key": crypto.randomUUID() },
        body: JSON.stringify({ decision, checklist: checked, note: note || null }),
      }),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["today"] }),
        queryClient.invalidateQueries({
          queryKey: ["plans", trigger.instrument_id],
        }),
      ]);
      onClose();
    },
  });

  const allChecked = checks.every(([key]) => checked[key]);
  return (
    <div className="fixed inset-0 z-50 grid place-items-start overflow-y-auto bg-ink-950/50 px-4 py-[8vh]">
      <section
        role="dialog"
        aria-modal="true"
        aria-labelledby="confirmation-title"
        className="mx-auto w-full max-w-xl rounded-2xl bg-paper p-5 shadow-2xl sm:p-6"
      >
        <div className="flex items-start justify-between gap-4">
          <div className="flex gap-3">
            <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-amber-100 text-ink-950">
              <ShieldCheck size={22} weight="duotone" aria-hidden />
            </span>
            <div>
              <h2 id="confirmation-title" className="m-0 text-xl font-semibold">
                行动前确认
              </h2>
              <p className="mb-0 mt-1 text-sm text-ink-600">
                {trigger.instrument.name} · 计划第 {trigger.plan_version.version_no} 版
              </p>
            </div>
          </div>
          <button
            type="button"
            aria-label="关闭"
            onClick={onClose}
            className="grid h-10 w-10 place-items-center rounded-lg text-ink-600 hover:bg-canvas"
          >
            <X size={20} aria-hidden />
          </button>
        </div>

        <div className="mt-5 rounded-xl border border-line bg-canvas p-4 text-sm">
          <p className="m-0 font-semibold">
            {trigger.plan_version.action === "BUY" ? "计划买入" : "计划卖出"}
            {trigger.plan_version.planned_quantity
              ? ` ${formatDecimal(trigger.plan_version.planned_quantity)} 股/份`
              : ""}
          </p>
          <p className="mb-0 mt-2 leading-6 text-ink-600">
            {trigger.plan_version.rationale}
          </p>
        </div>

        <fieldset className="mt-5 space-y-3">
          <legend className="mb-3 text-sm font-semibold">逐项确认</legend>
          {checks.map(([key, label]) => (
            <label
              key={key}
              className="flex cursor-pointer items-start gap-3 rounded-xl border border-line bg-white p-4 text-sm leading-6"
            >
              <input
                type="checkbox"
                checked={Boolean(checked[key])}
                onChange={(event) =>
                  setChecked((current) => ({
                    ...current,
                    [key]: event.target.checked,
                  }))
                }
                className="mt-1 h-4 w-4 accent-jade-700"
              />
              {label}
            </label>
          ))}
        </fieldset>

        <label className="mt-5 block text-sm font-medium">
          补充说明（选填）
          <textarea
            value={note}
            onChange={(event) => setNote(event.target.value)}
            rows={3}
            className="field mt-2 resize-y"
            placeholder="记录此刻仍然需要留意的风险"
          />
        </label>

        {confirm.isError && (
          <p role="alert" className="mt-4 text-sm text-red-700">
            {confirm.error instanceof ApiError
              ? confirm.error.message
              : "确认失败，请稍后重试。"}
          </p>
        )}
        <div className="mt-6 flex flex-col-reverse gap-3 sm:flex-row sm:justify-end">
          <button
            type="button"
            disabled={confirm.isPending}
            onClick={() => confirm.mutate("SKIP")}
            className="min-h-11 rounded-lg border border-line bg-white px-4 text-sm font-semibold text-ink-600"
          >
            本次不行动
          </button>
          <button
            type="button"
            disabled={!allChecked || confirm.isPending}
            onClick={() => confirm.mutate("PROCEED")}
            className="min-h-11 rounded-lg bg-jade-700 px-4 text-sm font-semibold text-white disabled:cursor-not-allowed disabled:opacity-45"
          >
            确认可以继续
          </button>
        </div>
        <p className="mb-0 mt-4 text-center text-xs leading-5 text-ink-600">
          这一步只保存你的行动许可。只有后续录入真实成交，账户和持仓才会变化。
        </p>
      </section>
    </div>
  );
}
