import {
  CheckCircle,
  Clock,
  ClockCounterClockwise,
  FloppyDisk,
  WarningCircle,
} from "@phosphor-icons/react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { useForm, useWatch } from "react-hook-form";

import { ApiError, apiRequest } from "../../services/api";
import type { Judgment } from "../../types/decisions";
import { AiDraftPanel } from "./AiDraftPanel";

interface JudgmentForm {
  thesis: string;
  evidence_for: string;
  evidence_against: string;
  invalidation_conditions: string;
  confidence: string;
  next_review_at: string;
}

const emptyForm: JudgmentForm = {
  thesis: "",
  evidence_for: "",
  evidence_against: "",
  invalidation_conditions: "",
  confidence: "",
  next_review_at: "",
};

function toLocalDateTime(value: string | null): string {
  if (!value) return "";
  const date = new Date(value);
  const local = new Date(date.getTime() - date.getTimezoneOffset() * 60_000);
  return local.toISOString().slice(0, 16);
}

function toPayload(form: JudgmentForm) {
  return {
    thesis: form.thesis,
    evidence_for: form.evidence_for,
    evidence_against: form.evidence_against,
    invalidation_conditions: form.invalidation_conditions,
    confidence: form.confidence ? Number(form.confidence) : null,
    next_review_at: form.next_review_at
      ? new Date(form.next_review_at).toISOString()
      : null,
  };
}

function formFromJudgment(judgment: Judgment | null): JudgmentForm {
  if (!judgment) return emptyForm;
  return {
    thesis: judgment.thesis,
    evidence_for: judgment.evidence_for,
    evidence_against: judgment.evidence_against,
    invalidation_conditions: judgment.invalidation_conditions,
    confidence: judgment.confidence?.toString() ?? "",
    next_review_at: toLocalDateTime(judgment.next_review_at),
  };
}

export function JudgmentPanel({ instrumentId }: { instrumentId: string }) {
  const queryClient = useQueryClient();
  const [saveState, setSaveState] = useState<
    "idle" | "saving" | "saved" | "error"
  >("idle");
  const [changeReason, setChangeReason] = useState("");
  const initialized = useRef(false);
  const versionRef = useRef(0);
  const lastSaved = useRef(JSON.stringify(emptyForm));

  const judgment = useQuery({
    queryKey: ["judgment", instrumentId],
    queryFn: () =>
      apiRequest<Judgment | null>(`/stocks/${instrumentId}/judgment`),
  });
  const { control, register, reset, setValue } = useForm<JudgmentForm>({
    defaultValues: emptyForm,
  });
  const values = useWatch({ control }) as JudgmentForm;
  const signature = JSON.stringify(values);

  useEffect(() => {
    if (judgment.isLoading || initialized.current) return;
    const initial = formFromJudgment(judgment.data ?? null);
    reset(initial);
    lastSaved.current = JSON.stringify(initial);
    versionRef.current = judgment.data?.draft_version ?? 0;
    initialized.current = true;
  }, [judgment.data, judgment.isLoading, reset]);

  const saveDraft = useMutation({
    mutationFn: ({
      form,
      formSignature,
    }: {
      form: JudgmentForm;
      formSignature: string;
    }) =>
      apiRequest<Judgment>(`/stocks/${instrumentId}/judgment/draft`, {
        method: "PUT",
        headers: { "If-Match": `"${versionRef.current}"` },
        body: JSON.stringify(toPayload(form)),
      }).then((result) => ({ result, formSignature })),
    onMutate: () => setSaveState("saving"),
    onSuccess: ({ result, formSignature }) => {
      versionRef.current = result.draft_version;
      lastSaved.current = formSignature;
      setSaveState("saved");
      queryClient.setQueryData<Judgment | null>(
        ["judgment", instrumentId],
        (current) =>
          current
            ? {
                ...current,
                ...result,
                versions: current.versions,
              }
            : result,
      );
    },
    onError: () => setSaveState("error"),
  });

  useEffect(() => {
    if (
      !initialized.current ||
      signature === lastSaved.current ||
      saveDraft.isPending
    ) {
      return;
    }
    setSaveState("idle");
    const timer = window.setTimeout(() => {
      saveDraft.mutate({ form: values, formSignature: signature });
    }, 900);
    return () => window.clearTimeout(timer);
  }, [saveDraft, saveDraft.isPending, signature, values]);

  const publish = useMutation({
    mutationFn: () =>
      apiRequest<Judgment>(`/stocks/${instrumentId}/judgment/publish`, {
        method: "POST",
        headers: {
          "If-Match": `"${versionRef.current}"`,
          "Idempotency-Key": crypto.randomUUID(),
        },
        body: JSON.stringify({
          change_reason: changeReason.trim() || null,
        }),
      }),
    onSuccess: (result) => {
      queryClient.setQueryData(["judgment", instrumentId], result);
      versionRef.current = result.draft_version;
      lastSaved.current = signature;
      setChangeReason("");
      setSaveState("saved");
    },
  });

  const data = judgment.data;
  const hasUnsavedChanges = initialized.current && signature !== lastSaved.current;
  if (judgment.isLoading) {
    return <p className="text-sm text-ink-600">正在读取判断记录…</p>;
  }
  if (judgment.isError) {
    return <p className="text-sm text-red-700">判断记录加载失败，请刷新后重试。</p>;
  }

  return (
    <>
    <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_360px]">
      <section className="rounded-2xl border border-line bg-paper p-5 shadow-soft sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="m-0 text-lg font-semibold">判断草稿</h2>
            <p className="mb-0 mt-1 text-xs text-ink-600">
              草稿会自动保存；只有主动发布后才成为不可修改的正式版本。
            </p>
          </div>
          <SaveIndicator state={saveState} dirty={hasUnsavedChanges} />
        </div>

        <div className="mt-6 space-y-5">
          <Field
            label="核心判断"
            hint="用一两句话写清为什么值得继续研究或持有。"
          >
            <textarea
              {...register("thesis")}
              rows={4}
              className="field mt-2 resize-y"
              placeholder="例如：竞争优势仍然存在，但当前价格缺少安全边际。"
            />
          </Field>
          <div className="grid gap-5 lg:grid-cols-2">
            <Field label="支持证据">
              <textarea
                {...register("evidence_for")}
                rows={4}
                className="field mt-2 resize-y"
                placeholder="哪些事实支持当前判断？"
              />
            </Field>
            <Field label="反对证据">
              <textarea
                {...register("evidence_against")}
                rows={4}
                className="field mt-2 resize-y"
                placeholder="哪些事实可能证明自己错了？"
              />
            </Field>
          </div>
          <Field
            label="判断失效条件"
            hint="写可观察、可复核的条件，不写“感觉不对”。"
          >
            <textarea
              {...register("invalidation_conditions")}
              rows={3}
              className="field mt-2 resize-y"
              placeholder="例如：核心产品量价连续两个季度同时恶化。"
            />
          </Field>
          <div className="grid gap-5 sm:grid-cols-2">
            <label className="text-sm font-medium">
              信心等级
              <select {...register("confidence")} className="field mt-2">
                <option value="">请选择</option>
                <option value="1">1 · 很低</option>
                <option value="2">2 · 偏低</option>
                <option value="3">3 · 中等</option>
                <option value="4">4 · 较高</option>
                <option value="5">5 · 很高</option>
              </select>
            </label>
            <label className="text-sm font-medium">
              下次复核时间
              <input
                {...register("next_review_at")}
                type="datetime-local"
                onInput={(event) =>
                  setValue("next_review_at", event.currentTarget.value, {
                    shouldDirty: true,
                  })
                }
                className="field mt-2"
              />
            </label>
          </div>
        </div>

        {(data?.published_version_count ?? 0) > 0 && (
          <label className="mt-6 block border-t border-line pt-5 text-sm font-medium">
            本次正式修改原因
            <textarea
              value={changeReason}
              onChange={(event) => setChangeReason(event.target.value)}
              rows={2}
              className="field mt-2 resize-y"
              placeholder="说明新版本相对上一版发生了什么变化"
            />
          </label>
        )}
        {(publish.isError || saveState === "error") && (
          <p role="alert" className="mt-4 text-sm text-red-700">
            {publish.error instanceof ApiError
              ? publish.error.message
              : saveState === "error"
                ? "自动保存失败，可能是草稿在其他页面发生了变化。请刷新确认。"
                : "发布失败，请稍后重试。"}
          </p>
        )}
        <div className="mt-6 flex justify-end">
          <button
            type="button"
            disabled={
              publish.isPending ||
              saveDraft.isPending ||
              hasUnsavedChanges ||
              ((data?.published_version_count ?? 0) > 0 &&
                !changeReason.trim())
            }
            onClick={() => publish.mutate()}
            className="min-h-11 rounded-lg bg-jade-700 px-5 text-sm font-semibold text-white disabled:cursor-not-allowed disabled:opacity-45"
          >
            {publish.isPending
              ? "正在发布"
              : `发布正式判断${data?.published_version_count ? ` v${data.published_version_count + 1}` : ""}`}
          </button>
        </div>
      </section>

      <aside className="rounded-2xl border border-line bg-paper p-5 sm:p-6">
        <div className="flex items-center gap-3">
          <ClockCounterClockwise size={21} className="text-jade-700" weight="duotone" aria-hidden />
          <h2 className="m-0 text-lg font-semibold">正式版本</h2>
        </div>
        {!data?.versions.length ? (
          <p className="mb-0 mt-5 text-sm leading-6 text-ink-600">
            还没有正式判断。先把草稿写完整，等待自动保存后再发布。
          </p>
        ) : (
          <div className="mt-5 space-y-3">
            {[...data.versions].reverse().map((version) => (
              <details
                key={version.id}
                className="rounded-xl border border-line bg-white p-4"
              >
                <summary className="cursor-pointer text-sm font-semibold">
                  v{version.version_no} · 信心 {version.confidence}/5
                </summary>
                <p className="mb-0 mt-3 text-sm leading-6">{version.thesis}</p>
                <p className="mb-0 mt-3 text-xs text-ink-600">
                  复核：{new Date(version.next_review_at).toLocaleString("zh-CN")}
                </p>
                {version.change_reason && (
                  <p className="mb-0 mt-2 rounded-lg bg-amber-100 px-3 py-2 text-xs leading-5">
                    修改原因：{version.change_reason}
                  </p>
                )}
              </details>
            ))}
          </div>
        )}
      </aside>
    </div>
    <AiDraftPanel instrumentId={instrumentId} />
    </>
  );
}

function Field({
  label,
  hint,
  children,
}: {
  label: string;
  hint?: string;
  children: React.ReactNode;
}) {
  return (
    <label className="block text-sm font-medium">
      {label}
      {hint && <span className="ml-2 text-xs font-normal text-ink-600">{hint}</span>}
      {children}
    </label>
  );
}

function SaveIndicator({
  state,
  dirty,
}: {
  state: "idle" | "saving" | "saved" | "error";
  dirty: boolean;
}) {
  if (state === "error") {
    return <span className="inline-flex items-center gap-1 text-xs text-red-700"><WarningCircle size={15} />保存失败</span>;
  }
  if (state === "saving") {
    return <span className="inline-flex items-center gap-1 text-xs text-ink-600"><Clock size={15} />正在保存</span>;
  }
  if (dirty || state === "idle") {
    return <span className="inline-flex items-center gap-1 text-xs text-ink-600"><FloppyDisk size={15} />等待自动保存</span>;
  }
  return <span className="inline-flex items-center gap-1 text-xs text-jade-700"><CheckCircle size={15} />已自动保存</span>;
}
