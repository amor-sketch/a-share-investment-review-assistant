import { ArrowLeft, BookOpenText, CheckCircle, Clock } from "@phosphor-icons/react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router";

import { ApiError, apiRequest } from "../../services/api";
import type { InvestmentCycle, InvestmentReview } from "../../types/reviews";

const money = new Intl.NumberFormat("zh-CN", {
  style: "currency",
  currency: "CNY",
});

export function ReviewPage() {
  const cycles = useQuery({
    queryKey: ["investments"],
    queryFn: () => apiRequest<InvestmentCycle[]>("/investments"),
  });
  return (
    <>
      <header className="mb-7">
        <h1 className="m-0 text-2xl font-semibold tracking-tight sm:text-3xl">复盘</h1>
        <p className="mb-0 mt-2 max-w-2xl text-sm leading-6 text-ink-600">每次从首次买入到清仓是一段独立投资；清仓后再买入，不会覆盖上一段经历。</p>
      </header>
      {cycles.isError && <p className="rounded-lg bg-red-50 p-4 text-sm text-red-800">投资周期加载失败，请刷新重试。</p>}
      {!cycles.isLoading && cycles.data?.length === 0 && (
        <section className="rounded-2xl border border-line bg-paper px-5 py-12 text-center shadow-soft">
          <BookOpenText className="mx-auto text-jade-700" size={36} weight="duotone" />
          <h2 className="mb-0 mt-4 text-lg font-semibold">还没有投资周期</h2>
          <p className="mx-auto mb-0 mt-2 max-w-lg text-sm leading-6 text-ink-600">在组合中记录首次买入后，这里会自动出现一段进行中的投资。</p>
        </section>
      )}
      <div className="grid gap-4 lg:grid-cols-2">
        {cycles.data?.map((cycle) => (
          <Link key={cycle.id} to={`/review/investments/${cycle.id}`} className="rounded-2xl border border-line bg-paper p-5 shadow-soft sm:p-6">
            <div className="flex items-start justify-between gap-4">
              <div><p className="m-0 text-xs font-medium text-ink-600">第 {cycle.cycle_no} 次投资</p><h2 className="mb-0 mt-1 text-lg font-semibold">{cycle.instrument.name}</h2><p className="mb-0 mt-1 text-xs text-ink-600">{cycle.instrument.canonical_code}</p></div>
              <span className={`rounded-full px-3 py-1 text-xs font-semibold ${cycle.status === "CLOSED" ? "bg-jade-100 text-jade-700" : "bg-amber-100 text-amber-900"}`}>{cycle.status === "CLOSED" ? "已清仓" : "持有中"}</span>
            </div>
            <dl className="mt-5 grid grid-cols-2 gap-4 text-sm">
              <div><dt className="text-ink-600">累计投入</dt><dd className="m-0 mt-1 font-semibold">{money.format(Number(cycle.invested_cost))}</dd></div>
              <div><dt className="text-ink-600">已实现盈亏</dt><dd className="m-0 mt-1 font-semibold">{money.format(Number(cycle.realized_pnl))}</dd></div>
            </dl>
            <p className="mb-0 mt-5 border-t border-line pt-4 text-sm font-semibold text-jade-700">{cycle.status === "CLOSED" ? cycle.review?.published_version_count ? "查看正式复盘" : "开始复盘" : "查看投资进度"}</p>
          </Link>
        ))}
      </div>
    </>
  );
}

type Draft = {
  plan_adherence: number | null;
  outcome_summary: string;
  what_worked: string;
  what_failed: string;
  lessons: string;
  next_rules: string[];
};

const emptyDraft: Draft = {
  plan_adherence: null,
  outcome_summary: "",
  what_worked: "",
  what_failed: "",
  lessons: "",
  next_rules: [],
};

export function InvestmentReviewPage() {
  const { cycleId = "" } = useParams();
  const queryClient = useQueryClient();
  const cycle = useQuery({
    queryKey: ["investment", cycleId],
    queryFn: () => apiRequest<InvestmentCycle>(`/investments/${cycleId}`),
  });
  const [draft, setDraft] = useState<Draft>(emptyDraft);
  const [version, setVersion] = useState(0);
  const [saveState, setSaveState] = useState("尚未修改");
  const [changeReason, setChangeReason] = useState("");
  const initialized = useRef(false);
  const lastSaved = useRef("");
  useEffect(() => {
    if (!cycle.data || initialized.current) return;
    const review = cycle.data.review;
    const initialDraft = review ? {
      plan_adherence: review.plan_adherence,
      outcome_summary: review.outcome_summary,
      what_worked: review.what_worked,
      what_failed: review.what_failed,
      lessons: review.lessons,
      next_rules: review.next_rules,
    } : emptyDraft;
    setDraft(initialDraft);
    lastSaved.current = JSON.stringify(initialDraft);
    setVersion(review?.draft_version ?? 0);
    initialized.current = true;
  }, [cycle.data]);
  const save = useMutation({
    mutationFn: (body: Draft) =>
      apiRequest<InvestmentReview>(`/investments/${cycleId}/review/draft`, {
        method: "PUT",
        headers: { "If-Match": `"${version}"` },
        body: JSON.stringify(body),
      }),
    onSuccess: (review, variables) => {
      setVersion(review.draft_version);
      lastSaved.current = JSON.stringify(variables);
      setSaveState("已自动保存");
      queryClient.setQueryData<InvestmentCycle>(["investment", cycleId], (old) => old ? { ...old, review } : old);
    },
    onError: (error) => setSaveState(error instanceof ApiError ? error.message : "自动保存失败"),
  });
  const saveRef = useRef(save.mutate);
  useEffect(() => {
    saveRef.current = save.mutate;
  }, [save.mutate]);
  useEffect(() => {
    if (!initialized.current || cycle.data?.status !== "CLOSED") return;
    if (JSON.stringify(draft) === lastSaved.current) return;
    setSaveState("等待自动保存");
    const timer = window.setTimeout(() => saveRef.current(draft), 700);
    return () => window.clearTimeout(timer);
  }, [draft, cycle.data?.status]);
  const publish = useMutation({
    mutationFn: () =>
      apiRequest<InvestmentReview>(`/investments/${cycleId}/review/publish`, {
        method: "POST",
        headers: { "If-Match": `"${version}"`, "Idempotency-Key": crypto.randomUUID() },
        body: JSON.stringify({ change_reason: changeReason || null }),
      }),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["investment", cycleId] }),
        queryClient.invalidateQueries({ queryKey: ["investments"] }),
      ]);
    },
  });
  if (!cycle.data) return <p className="rounded-2xl border border-line bg-paper p-6 text-sm text-ink-600">正在读取投资周期…</p>;
  const item = cycle.data;
  const dirty = JSON.stringify(draft) !== lastSaved.current;
  const update = (field: keyof Draft, value: Draft[keyof Draft]) => setDraft((current) => ({ ...current, [field]: value }));
  return (
    <>
      <Link to="/review/investments" className="mb-5 inline-flex min-h-10 items-center gap-2 text-sm font-medium text-ink-600"><ArrowLeft size={17} /> 返回复盘</Link>
      <header className="flex flex-col justify-between gap-4 sm:flex-row sm:items-start">
        <div><p className="m-0 text-sm text-ink-600">第 {item.cycle_no} 次投资</p><h1 className="mb-0 mt-1 text-2xl font-semibold sm:text-3xl">{item.instrument.name}</h1><p className="mb-0 mt-2 text-sm text-ink-600">{new Date(item.opened_at).toLocaleDateString("zh-CN")} — {item.closed_at ? new Date(item.closed_at).toLocaleDateString("zh-CN") : "持有中"}</p></div>
        <span className="rounded-full bg-jade-100 px-3 py-2 text-xs font-semibold text-jade-700">{item.status === "CLOSED" ? "已清仓" : "持有中"}</span>
      </header>
      <section className="mt-6 grid gap-4 sm:grid-cols-3">
        <div className="rounded-xl border border-line bg-paper p-4"><p className="m-0 text-xs text-ink-600">累计投入</p><p className="mb-0 mt-2 font-semibold">{money.format(Number(item.invested_cost))}</p></div>
        <div className="rounded-xl border border-line bg-paper p-4"><p className="m-0 text-xs text-ink-600">已实现盈亏</p><p className="mb-0 mt-2 font-semibold">{money.format(Number(item.realized_pnl))}</p></div>
        <div className="rounded-xl border border-line bg-paper p-4"><p className="m-0 text-xs text-ink-600">现金分红</p><p className="mb-0 mt-2 font-semibold">{money.format(Number(item.dividend_income))}</p></div>
      </section>
      {item.status !== "CLOSED" ? (
        <section className="mt-5 rounded-2xl border border-amber-200 bg-amber-50 p-6"><Clock size={24} /><h2 className="mb-0 mt-3 text-lg font-semibold">清仓后开放复盘</h2><p className="mb-0 mt-2 text-sm text-amber-900">持有期间可以继续更新判断和计划，系统不会提前用未完成结果生成结论。</p></section>
      ) : (
        <section className="mt-5 rounded-2xl border border-line bg-paper p-5 shadow-soft sm:p-6">
          <div className="flex items-center justify-between"><h2 className="m-0 text-lg font-semibold">复盘草稿</h2><span className="text-xs text-ink-600">{save.isPending ? "正在保存…" : saveState}</span></div>
          <div className="mt-5 space-y-5">
            <label className="block text-sm font-medium">计划执行评分<select aria-label="计划执行评分" value={draft.plan_adherence ?? ""} onChange={(e) => update("plan_adherence", e.target.value ? Number(e.target.value) : null)} className="mt-2 min-h-11 w-full rounded-lg border border-line bg-white px-3"><option value="">请选择</option>{[1,2,3,4,5].map((n) => <option value={n} key={n}>{n} 分</option>)}</select></label>
            {([["outcome_summary","最终结果"],["what_worked","哪些做得好"],["what_failed","哪些需要改进"],["lessons","这次学到了什么"]] as const).map(([field,label]) => <label key={field} className="block text-sm font-medium">{label}<textarea aria-label={label} value={draft[field]} onChange={(e) => update(field, e.target.value)} rows={4} className="mt-2 w-full rounded-lg border border-line p-3" /></label>)}
            <label className="block text-sm font-medium">带入下次的纪律<textarea aria-label="带入下次的纪律" value={draft.next_rules.join("\n")} onChange={(e) => update("next_rules", e.target.value.split("\n").filter(Boolean))} rows={3} placeholder="每行一条" className="mt-2 w-full rounded-lg border border-line p-3" /></label>
            {(item.review?.published_version_count ?? 0) > 0 && (
              <label className="block text-sm font-medium">修改正式复盘的原因
                <textarea aria-label="修改正式复盘的原因" value={changeReason} onChange={(e) => setChangeReason(e.target.value)} rows={2} className="mt-2 w-full rounded-lg border border-line p-3" />
              </label>
            )}
          </div>
          {publish.isError && <p role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-800">{publish.error instanceof ApiError ? publish.error.message : "发布失败"}</p>}
          <button disabled={publish.isPending || save.isPending || dirty} onClick={() => publish.mutate()} className="mt-6 inline-flex min-h-11 items-center gap-2 rounded-lg bg-jade-700 px-5 text-sm font-semibold text-white disabled:opacity-50"><CheckCircle size={18} /> {publish.isPending ? "正在发布…" : "发布正式复盘"}</button>
          {(item.review?.versions.length ?? 0) > 0 && <div className="mt-7 border-t border-line pt-5"><h3 className="m-0 text-sm font-semibold">正式版本</h3>{item.review?.versions.map((entry) => <p key={entry.id} className="mb-0 mt-3 text-sm text-ink-600">v{entry.version_no} · {new Date(entry.created_at).toLocaleString("zh-CN")}</p>)}</div>}
        </section>
      )}
    </>
  );
}
