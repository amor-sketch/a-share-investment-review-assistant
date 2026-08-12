import { DownloadSimple, PlugsConnected, Trash } from "@phosphor-icons/react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FormEvent, useState } from "react";
import { useNavigate } from "react-router";

import { ApiError, apiRequest } from "../../services/api";
import type { BrokerConnection, BrokerSyncJob } from "../../types/brokers";
import type { Account } from "../../types/portfolio";

function message(error: unknown, fallback: string) {
  return error instanceof ApiError ? error.message : fallback;
}

export function SettingsPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const accounts = useQuery({
    queryKey: ["accounts"],
    queryFn: () => apiRequest<Account[]>("/accounts"),
  });
  const connections = useQuery({
    queryKey: ["broker-connections"],
    queryFn: () => apiRequest<BrokerConnection[]>("/broker-connections"),
  });
  const createConnection = useMutation({
    mutationFn: (payload: object) =>
      apiRequest<BrokerConnection>("/broker-connections", {
        method: "POST",
        headers: { "Idempotency-Key": crypto.randomUUID() },
        body: JSON.stringify(payload),
      }),
    onSuccess: async () => {
      setError("");
      setNotice("连接已保存。请先验证上游明确声明为只读，再同步成交。");
      await queryClient.invalidateQueries({ queryKey: ["broker-connections"] });
    },
    onError: (caught) => setError(message(caught, "保存连接失败")),
  });
  const testConnection = useMutation({
    mutationFn: (id: string) =>
      apiRequest<{ ok: boolean; message: string }>(`/broker-connections/${id}/test`, {
        method: "POST",
      }),
    onSuccess: async (result) => {
      setNotice(result.message);
      await queryClient.invalidateQueries({ queryKey: ["broker-connections"] });
    },
    onError: (caught) => setError(message(caught, "连接验证失败")),
  });
  const syncConnection = useMutation({
    mutationFn: (id: string) =>
      apiRequest<BrokerSyncJob>(`/broker-connections/${id}/sync`, {
        method: "POST",
        headers: { "Idempotency-Key": crypto.randomUUID() },
      }),
    onSuccess: async (job) => {
      setNotice(`同步完成：新增 ${job.imported_count} 笔，跳过重复 ${job.duplicate_count} 笔。`);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["broker-connections"] }),
        queryClient.invalidateQueries({ queryKey: ["accounts"] }),
      ]);
    },
    onError: (caught) => setError(message(caught, "同步失败")),
  });
  const deleteAccount = useMutation({
    mutationFn: (payload: object) =>
      apiRequest("/auth/me", { method: "DELETE", body: JSON.stringify(payload) }),
    onSuccess: () => navigate("/auth/login", { replace: true }),
    onError: (caught) => setError(message(caught, "账户删除失败")),
  });

  function submitConnection(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    createConnection.mutate({
      account_id: values.get("account_id"),
      display_name: values.get("display_name"),
      base_url: values.get("base_url"),
      access_token: values.get("access_token"),
    });
  }

  function submitDeletion(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    deleteAccount.mutate({
      password: values.get("password"),
      confirmation: values.get("confirmation"),
    });
  }

  return (
    <>
      <header className="mb-7">
        <h1 className="m-0 text-2xl font-semibold tracking-tight sm:text-3xl">个人设置</h1>
        <p className="mb-0 mt-2 max-w-2xl text-sm leading-6 text-ink-600">
          管理只读券商连接、个人数据导出与账户生命周期。
        </p>
      </header>
      {(notice || error) && (
        <p role={error ? "alert" : "status"} className={`rounded-xl border p-4 text-sm ${error ? "border-red-200 bg-red-50 text-red-800" : "border-jade-100 bg-jade-100/60 text-jade-700"}`}>
          {error || notice}
        </p>
      )}
      <section className="mt-5 rounded-2xl border border-line bg-paper p-5 shadow-soft sm:p-6">
        <div className="flex items-start gap-3">
          <PlugsConnected size={24} className="text-jade-700" />
          <div>
            <h2 className="m-0 text-lg font-semibold">券商只读连接</h2>
            <p className="mb-0 mt-1 text-sm text-ink-600">仅通过 HTTPS GET 读取成交。系统没有下单、撤单或资金划转接口。</p>
          </div>
        </div>
        <form onSubmit={submitConnection} className="mt-5 grid gap-3 md:grid-cols-2">
          <label className="text-sm font-medium">目标账户
            <select name="account_id" required className="field mt-2">
              <option value="">请选择</option>
              {accounts.data?.map((account) => <option key={account.id} value={account.id}>{account.name}</option>)}
            </select>
          </label>
          <label className="text-sm font-medium">连接名称<input name="display_name" required className="field mt-2" placeholder="例如：我的只读账单" /></label>
          <label className="text-sm font-medium">服务地址<input name="base_url" required type="url" className="field mt-2" placeholder="https://broker-gateway.example.com/" /></label>
          <label className="text-sm font-medium">只读访问令牌<input name="access_token" required type="password" className="field mt-2" autoComplete="off" /></label>
          <button disabled={createConnection.isPending} className="min-h-11 rounded-lg bg-jade-700 px-5 text-sm font-semibold text-white md:col-span-2 md:justify-self-start">保存只读连接</button>
        </form>
        <div className="mt-5 space-y-3">
          {connections.data?.map((item) => (
            <article key={item.id} className="rounded-xl border border-line bg-white p-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div><p className="m-0 text-sm font-semibold">{item.display_name}</p><p className="mb-0 mt-1 text-xs text-ink-600">{item.status} · 凭据 {item.credential_hint}</p></div>
                <div className="flex gap-2">
                  <button onClick={() => testConnection.mutate(item.id)} className="min-h-10 rounded-lg border border-line px-3 text-sm font-semibold">验证只读</button>
                  <button disabled={item.status !== "ACTIVE"} onClick={() => syncConnection.mutate(item.id)} className="min-h-10 rounded-lg bg-ink-950 px-3 text-sm font-semibold text-white disabled:opacity-40">同步成交</button>
                </div>
              </div>
              {item.last_error && <p className="mb-0 mt-2 text-xs text-red-700">{item.last_error}</p>}
            </article>
          ))}
          {!connections.isLoading && connections.data?.length === 0 && <p className="rounded-xl bg-canvas p-4 text-sm text-ink-600">还没有券商连接；标准 CSV 始终可作为无供应商兜底。</p>}
        </div>
      </section>
      <section className="mt-5 rounded-2xl border border-line bg-paper p-5 shadow-soft sm:p-6">
        <h2 className="m-0 text-lg font-semibold">数据权利</h2>
        <p className="mt-2 text-sm leading-6 text-ink-600">导出文件包含你的正式记录、历史版本和审计记录，但不包含密码、令牌或加密凭据。</p>
        <a href="/api/v2/auth/export" className="inline-flex min-h-11 items-center gap-2 rounded-lg border border-line bg-white px-4 text-sm font-semibold text-ink-950"><DownloadSimple size={18} />导出全部个人数据</a>
        <form onSubmit={submitDeletion} className="mt-6 rounded-xl border border-red-200 bg-red-50 p-4">
          <h3 className="m-0 text-sm font-semibold text-red-900">永久删除账户</h3>
          <p className="text-xs leading-5 text-red-800">此操作会删除账户、成交、判断、计划、复盘、导入文件和券商连接，且不可恢复。建议先导出。</p>
          <div className="grid gap-3 sm:grid-cols-2">
            <input required name="password" type="password" className="field" placeholder="当前密码" autoComplete="current-password" />
            <input required name="confirmation" className="field" placeholder="输入：永久删除我的账户" />
          </div>
          <button disabled={deleteAccount.isPending} className="mt-3 inline-flex min-h-10 items-center gap-2 rounded-lg bg-red-800 px-4 text-sm font-semibold text-white"><Trash size={17} />永久删除</button>
        </form>
      </section>
    </>
  );
}
