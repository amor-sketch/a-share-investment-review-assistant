import { CheckCircle, FileCsv, UploadSimple, Warning } from "@phosphor-icons/react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FormEvent, useState } from "react";

import { ApiError, apiRequest } from "../../services/api";
import type { ImportJob } from "../../types/imports";
import type { Account } from "../../types/portfolio";

const fields = [
  ["code", "证券代码"],
  ["side", "买卖方向"],
  ["executed_at", "成交时间"],
  ["trade_date", "成交日期"],
  ["trade_time", "成交时刻"],
  ["price", "成交价格"],
  ["quantity", "成交数量"],
  ["commission", "佣金"],
  ["transfer_fee", "过户费"],
  ["stamp_duty", "印花税"],
  ["other_fee", "其他费用"],
  ["external_ref", "成交编号"],
  ["note", "备注"],
] as const;

function statusLabel(status: ImportJob["status"]) {
  return {
    UPLOADED: "等待字段映射",
    PREVIEWED: "等待确认",
    CONFIRMED: "正在入账",
    COMPLETED: "已完成",
    FAILED: "失败",
  }[status];
}

export function ImportsPage() {
  const queryClient = useQueryClient();
  const [selected, setSelected] = useState<ImportJob | null>(null);
  const [error, setError] = useState("");
  const accounts = useQuery({
    queryKey: ["accounts"],
    queryFn: () => apiRequest<Account[]>("/accounts"),
  });
  const jobs = useQuery({
    queryKey: ["imports"],
    queryFn: () => apiRequest<ImportJob[]>("/imports"),
  });
  const upload = useMutation({
    mutationFn: (form: FormData) =>
      apiRequest<ImportJob>("/imports", {
        method: "POST",
        headers: { "Idempotency-Key": crypto.randomUUID() },
        body: form,
      }),
    onSuccess: async (job) => {
      setSelected(job);
      setError("");
      await queryClient.invalidateQueries({ queryKey: ["imports"] });
    },
    onError: (caught) => setError(caught instanceof ApiError ? caught.message : "上传失败"),
  });
  const preview = useMutation({
    mutationFn: ({ id, mapping }: { id: string; mapping: Record<string, string> }) =>
      apiRequest<ImportJob>(`/imports/${id}/preview`, {
        method: "POST",
        body: JSON.stringify({ mapping }),
      }),
    onSuccess: (job) => {
      setSelected(job);
      void queryClient.invalidateQueries({ queryKey: ["imports"] });
    },
    onError: (caught) => setError(caught instanceof ApiError ? caught.message : "预检失败"),
  });
  const confirm = useMutation({
    mutationFn: (id: string) =>
      apiRequest<ImportJob>(`/imports/${id}/confirm`, {
        method: "POST",
        headers: { "Idempotency-Key": crypto.randomUUID() },
      }),
    onSuccess: async (job) => {
      setSelected(job);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["imports"] }),
        queryClient.invalidateQueries({ queryKey: ["accounts"] }),
        queryClient.invalidateQueries({ queryKey: ["notifications"] }),
      ]);
    },
    onError: (caught) => setError(caught instanceof ApiError ? caught.message : "确认入账失败"),
  });
  function uploadFile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    upload.mutate(form);
  }
  function remap(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selected) return;
    const values = new FormData(event.currentTarget);
    const mapping = Object.fromEntries(
      fields
        .map(([key]) => [key, String(values.get(key) ?? "")])
        .filter(([, value]) => value),
    );
    preview.mutate({ id: selected.id, mapping });
  }
  return (
    <>
      <header className="mb-7">
        <h1 className="m-0 text-2xl font-semibold tracking-tight sm:text-3xl">数据导入</h1>
        <p className="mb-0 mt-2 max-w-2xl text-sm leading-6 text-ink-600">上传标准CSV后先预检，再确认入账；重复文件和重复成交不会直接写入账户。</p>
      </header>
      <section className="rounded-2xl border border-line bg-paper p-5 shadow-soft sm:p-6">
        <form onSubmit={uploadFile} className="grid gap-4 sm:grid-cols-[1fr_1fr_auto] sm:items-end">
          <label className="block text-sm font-medium">目标账户
            <select name="account_id" required className="mt-2 min-h-11 w-full rounded-lg border border-line bg-white px-3">
              <option value="">请选择账户</option>
              {accounts.data?.map((account) => <option key={account.id} value={account.id}>{account.name}</option>)}
            </select>
          </label>
          <label className="block text-sm font-medium">成交CSV
            <input name="file" required type="file" accept=".csv,text/csv" className="mt-2 block min-h-11 w-full rounded-lg border border-line bg-white p-2 text-sm" />
          </label>
          <button disabled={upload.isPending} className="inline-flex min-h-11 items-center justify-center gap-2 rounded-lg bg-jade-700 px-5 text-sm font-semibold text-white disabled:opacity-50"><UploadSimple size={18} /> {upload.isPending ? "正在预检…" : "上传并预检"}</button>
        </form>
      </section>
      {error && <p role="alert" className="mt-4 rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800">{error}</p>}
      <div className="mt-5 grid gap-5 xl:grid-cols-[0.7fr_1.3fr]">
        <section className="rounded-2xl border border-line bg-paper p-5 shadow-soft">
          <h2 className="m-0 text-lg font-semibold">导入记录</h2>
          <div className="mt-4 space-y-2">
            {jobs.data?.map((job) => (
              <button key={job.id} onClick={() => setSelected(job)} className={`w-full rounded-xl border p-4 text-left ${selected?.id === job.id ? "border-jade-700 bg-jade-100/40" : "border-line bg-white"}`}>
                <p className="m-0 truncate text-sm font-semibold">{job.filename}</p>
                <p className="mb-0 mt-1 text-xs text-ink-600">{statusLabel(job.status)} · {job.total_rows} 行</p>
              </button>
            ))}
            {!jobs.isLoading && jobs.data?.length === 0 && <p className="rounded-xl bg-canvas p-4 text-sm text-ink-600">还没有导入任务。</p>}
          </div>
        </section>
        <section className="rounded-2xl border border-line bg-paper p-5 shadow-soft sm:p-6">
          {!selected ? (
            <div className="py-10 text-center"><FileCsv className="mx-auto text-jade-700" size={34} /><h2 className="mb-0 mt-3 text-lg font-semibold">选择一个导入任务</h2><p className="mb-0 mt-2 text-sm text-ink-600">这里会显示字段映射、逐行校验和去重结果。</p></div>
          ) : (
            <>
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div><h2 className="m-0 text-lg font-semibold">{selected.filename}</h2><p className="mb-0 mt-1 text-xs text-ink-600">{statusLabel(selected.status)}</p></div>
                <div className="flex gap-2 text-xs"><span className="rounded-full bg-jade-100 px-3 py-1 text-jade-700">有效 {selected.valid_rows}</span><span className="rounded-full bg-amber-100 px-3 py-1 text-amber-900">重复 {selected.duplicate_rows}</span><span className="rounded-full bg-red-100 px-3 py-1 text-red-800">错误 {selected.error_rows}</span></div>
              </div>
              {selected.status !== "COMPLETED" && (
                <form onSubmit={remap} className="mt-5 rounded-xl bg-canvas p-4">
                  <h3 className="m-0 text-sm font-semibold">字段映射</h3>
                  <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                    {fields.map(([key,label]) => <label key={key} className="text-xs font-medium">{label}<select name={key} defaultValue={selected.column_mapping[key] ?? ""} className="mt-1 min-h-10 w-full rounded-lg border border-line bg-white px-2"><option value="">不导入</option>{selected.source_headers.map((header) => <option key={header} value={header}>{header}</option>)}</select></label>)}
                  </div>
                  <button disabled={preview.isPending} className="mt-4 min-h-10 rounded-lg border border-line bg-white px-4 text-sm font-semibold">重新预检</button>
                </form>
              )}
              <div className="mt-5 space-y-2">
                {selected.rows.slice(0, 100).map((row) => (
                  <article key={row.id} className="grid gap-2 rounded-xl border border-line p-3 text-xs sm:grid-cols-[55px_90px_1fr]">
                    <span>第 {row.row_no} 行</span>
                    <span className={row.status === "ERROR" ? "text-red-700" : row.status === "DUPLICATE" ? "text-amber-800" : "text-jade-700"}>{row.status === "VALID" ? "可导入" : row.status === "IMPORTED" ? "已入账" : row.status === "DUPLICATE" ? "重复" : "错误"}</span>
                    <span className="text-ink-600">{row.error_message ?? `${row.normalized_data.canonical_code ?? row.normalized_data.code} · ${row.normalized_data.side ?? ""} · ${row.normalized_data.quantity ?? ""}`}</span>
                  </article>
                ))}
              </div>
              {selected.status === "PREVIEWED" && (
                <div className="mt-5 flex flex-col gap-3 rounded-xl border border-amber-200 bg-amber-50 p-4 sm:flex-row sm:items-center sm:justify-between">
                  <p className="m-0 text-sm text-amber-900"><Warning className="mr-2 inline" size={17} />确认后仅有效行入账，重复和错误行会保留但不会生成成交。</p>
                  <button disabled={!selected.valid_rows || confirm.isPending} onClick={() => confirm.mutate(selected.id)} className="min-h-10 shrink-0 rounded-lg bg-ink-950 px-4 text-sm font-semibold text-white disabled:opacity-50">{confirm.isPending ? "正在入账…" : "确认导入"}</button>
                </div>
              )}
              {selected.status === "COMPLETED" && <p className="mt-5 rounded-xl bg-jade-100 p-4 text-sm font-medium text-jade-700"><CheckCircle className="mr-2 inline" size={18} />已完成，共入账 {selected.imported_rows} 笔成交。</p>}
            </>
          )}
        </section>
      </div>
    </>
  );
}
