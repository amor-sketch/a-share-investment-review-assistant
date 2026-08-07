import { ChartPieSlice, Plus, X } from "@phosphor-icons/react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FormEvent, useState } from "react";
import { Link } from "react-router";

import { ApiError, apiRequest } from "../../services/api";
import type { Instrument } from "../../types/market";
import type { Account } from "../../types/portfolio";

const cny = new Intl.NumberFormat("zh-CN", {
  style: "currency",
  currency: "CNY",
  minimumFractionDigits: 2,
});
const key = () => crypto.randomUUID();

function localDateTime() {
  const now = new Date();
  const day = now.getDay();
  if (day === 0) now.setDate(now.getDate() - 2);
  if (day === 6) now.setDate(now.getDate() - 1);
  const minutes = now.getHours() * 60 + now.getMinutes();
  if (minutes < 570 || (minutes > 690 && minutes < 780) || minutes > 900) {
    now.setHours(14, 30, 0, 0);
  }
  now.setMinutes(now.getMinutes() - now.getTimezoneOffset());
  return now.toISOString().slice(0, 16);
}

function Modal({
  title,
  children,
  onClose,
}: {
  title: string;
  children: React.ReactNode;
  onClose: () => void;
}) {
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-ink-950/45 sm:items-center sm:p-5">
      <section
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className="max-h-[92vh] w-full overflow-y-auto rounded-t-2xl bg-paper p-5 shadow-2xl sm:max-w-xl sm:rounded-2xl sm:p-6"
      >
        <div className="flex items-center justify-between">
          <h2 className="m-0 text-xl font-semibold">{title}</h2>
          <button type="button" aria-label="关闭" onClick={onClose} className="grid size-10 place-items-center rounded-full border border-line">
            <X size={18} />
          </button>
        </div>
        {children}
      </section>
    </div>
  );
}

function AccountForm({ onClose }: { onClose: () => void }) {
  const queryClient = useQueryClient();
  const [error, setError] = useState("");
  const create = useMutation({
    mutationFn: (body: object) =>
      apiRequest<Account>("/accounts", {
        method: "POST",
        headers: { "Idempotency-Key": key() },
        body: JSON.stringify(body),
      }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["accounts"] });
      onClose();
    },
    onError: (caught) =>
      setError(caught instanceof ApiError ? caught.message : "账户创建失败，请重试。"),
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    create.mutate({
      name: values.get("name"),
      opening_cash: values.get("opening_cash"),
      commission_rate: values.get("commission_rate"),
      minimum_commission: values.get("minimum_commission"),
    });
  }
  return (
    <form onSubmit={submit} className="mt-6 space-y-4">
      <label className="block text-sm font-medium">
        账户名称
        <input name="name" required maxLength={120} placeholder="例如：长期投资账户" className="mt-2 min-h-11 w-full rounded-lg border border-line px-3" />
      </label>
      <label className="block text-sm font-medium">
        开户资金（元）
        <input name="opening_cash" required type="number" min="0" step="0.01" defaultValue="100000" className="mt-2 min-h-11 w-full rounded-lg border border-line px-3" />
      </label>
      <div className="grid gap-4 sm:grid-cols-2">
        <label className="block text-sm font-medium">
          佣金率
          <input name="commission_rate" required type="number" min="0" max="1" step="0.00000001" defaultValue="0.0003" className="mt-2 min-h-11 w-full rounded-lg border border-line px-3" />
        </label>
        <label className="block text-sm font-medium">
          最低佣金（元）
          <input name="minimum_commission" required type="number" min="0" step="0.01" defaultValue="5" className="mt-2 min-h-11 w-full rounded-lg border border-line px-3" />
        </label>
      </div>
      <p className="text-xs leading-5 text-ink-600">佣金因券商和账户而异，请按实际合同填写；法定税费按成交日期自动计算。</p>
      {error && <p role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-800">{error}</p>}
      <button disabled={create.isPending} className="min-h-11 w-full rounded-lg bg-jade-700 px-4 text-sm font-semibold text-white disabled:opacity-60">
        {create.isPending ? "正在创建…" : "创建人民币账户"}
      </button>
    </form>
  );
}

function TradeForm({ account, onClose }: { account: Account; onClose: () => void }) {
  const queryClient = useQueryClient();
  const [error, setError] = useState("");
  const instruments = useQuery({
    queryKey: ["instruments", "trade"],
    queryFn: () => apiRequest<Instrument[]>("/stocks/search?limit=30"),
  });
  const create = useMutation({
    mutationFn: (body: object) =>
      apiRequest(`/accounts/${account.id}/trades`, {
        method: "POST",
        headers: { "Idempotency-Key": key() },
        body: JSON.stringify(body),
      }),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["accounts"] }),
        queryClient.invalidateQueries({ queryKey: ["positions"] }),
      ]);
      onClose();
    },
    onError: (caught) =>
      setError(caught instanceof ApiError ? caught.message : "成交保存失败，请重试。"),
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    create.mutate({
      instrument_id: values.get("instrument_id"),
      side: values.get("side"),
      executed_at: new Date(String(values.get("executed_at"))).toISOString(),
      price: values.get("price"),
      quantity: values.get("quantity"),
      fee_mode: "AUTO",
      other_fee: "0",
      note: values.get("note") || null,
    });
  }
  return (
    <form onSubmit={submit} className="mt-6 space-y-4">
      <label className="block text-sm font-medium">
        股票或ETF
        <select name="instrument_id" required className="mt-2 min-h-11 w-full rounded-lg border border-line bg-white px-3">
          <option value="">请选择</option>
          {instruments.data?.map((item) => (
            <option value={item.id} key={item.id}>{item.name} · {item.canonical_code}</option>
          ))}
        </select>
      </label>
      <div className="grid grid-cols-2 gap-4">
        <label className="block text-sm font-medium">
          方向
          <select name="side" className="mt-2 min-h-11 w-full rounded-lg border border-line bg-white px-3">
            <option value="BUY">买入</option>
            <option value="SELL">卖出</option>
          </select>
        </label>
        <label className="block text-sm font-medium">
          成交时间
          <input name="executed_at" required type="datetime-local" defaultValue={localDateTime()} className="mt-2 min-h-11 w-full rounded-lg border border-line px-3" />
        </label>
      </div>
      <div className="grid grid-cols-2 gap-4">
        <label className="block text-sm font-medium">
          成交价（元）
          <input name="price" required type="number" min="0.001" step="0.001" className="mt-2 min-h-11 w-full rounded-lg border border-line px-3" />
        </label>
        <label className="block text-sm font-medium">
          数量（股/份）
          <input name="quantity" required type="number" min="1" step="1" className="mt-2 min-h-11 w-full rounded-lg border border-line px-3" />
        </label>
      </div>
      <label className="block text-sm font-medium">
        备注（可选）
        <textarea name="note" rows={3} className="mt-2 w-full rounded-lg border border-line p-3" />
      </label>
      <div className="rounded-lg bg-amber-50 p-3 text-xs leading-5 text-amber-900">
        未关联行动前确认时，系统会如实标记为“无计划成交”。费用按本账户设置和成交日法定规则估算。
      </div>
      {error && <p role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-800">{error}</p>}
      <button disabled={create.isPending} className="min-h-11 w-full rounded-lg bg-ink-950 px-4 text-sm font-semibold text-white disabled:opacity-60">
        {create.isPending ? "正在核对并入账…" : "确认记录成交"}
      </button>
    </form>
  );
}

export function PortfolioPage() {
  const [showAccount, setShowAccount] = useState(false);
  const [tradeAccount, setTradeAccount] = useState<Account | null>(null);
  const accounts = useQuery({
    queryKey: ["accounts"],
    queryFn: () => apiRequest<Account[]>("/accounts"),
  });
  const totalCash = accounts.data?.reduce((sum, item) => sum + Number(item.cash_balance), 0) ?? 0;
  const positionCount = accounts.data?.reduce((sum, item) => sum + item.positions.length, 0) ?? 0;
  return (
    <>
      <header className="mb-7 flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <h1 className="m-0 text-2xl font-semibold tracking-tight sm:text-3xl">组合</h1>
          <p className="mb-0 mt-2 max-w-2xl text-sm leading-6 text-ink-600">现金来自不可修改的事实账本，持仓由成交和公司行动随时重建。</p>
        </div>
        <button onClick={() => setShowAccount(true)} className="inline-flex min-h-11 items-center justify-center gap-2 rounded-lg bg-jade-700 px-4 text-sm font-semibold text-white">
          <Plus size={17} weight="bold" /> 创建账户
        </button>
      </header>
      {accounts.isError && <p role="alert" className="rounded-lg bg-red-50 p-4 text-sm text-red-800">组合加载失败，请刷新重试。</p>}
      {(accounts.data?.length ?? 0) > 0 && (
        <section className="mb-4 grid gap-4 sm:grid-cols-2">
          <div className="rounded-2xl bg-ink-950 p-5 text-white"><p className="m-0 text-sm text-white/60">账户现金合计</p><p className="mb-0 mt-2 text-2xl font-semibold">{cny.format(totalCash)}</p></div>
          <div className="rounded-2xl border border-line bg-paper p-5"><p className="m-0 text-sm text-ink-600">当前持仓</p><p className="mb-0 mt-2 text-2xl font-semibold">{positionCount} 项</p></div>
        </section>
      )}
      {!accounts.isLoading && accounts.data?.length === 0 && (
        <section className="rounded-2xl border border-line bg-paper px-5 py-12 text-center shadow-soft">
          <ChartPieSlice className="mx-auto text-jade-700" size={36} weight="duotone" />
          <h2 className="mb-0 mt-4 text-lg font-semibold">还没有人民币账户</h2>
          <p className="mx-auto mb-0 mt-2 max-w-lg text-sm leading-6 text-ink-600">创建账户后即可记录真实现金与手工成交。系统不会生成模拟持仓。</p>
        </section>
      )}
      <div className="space-y-4">
        {accounts.data?.map((account) => (
          <section key={account.id} className="rounded-2xl border border-line bg-paper p-5 shadow-soft sm:p-6">
            <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
              <div><h2 className="m-0 text-lg font-semibold">{account.name}</h2><p className="mb-0 mt-1 text-sm text-ink-600">可用现金 {cny.format(Number(account.cash_balance))}</p></div>
              <button onClick={() => setTradeAccount(account)} className="min-h-10 rounded-lg bg-ink-950 px-4 text-sm font-semibold text-white">记录成交</button>
            </div>
            {account.positions.length ? (
              <div className="mt-5 grid gap-3">
                {account.positions.map((position) => (
                  <Link to={`/stocks/${position.instrument_id}?tab=position`} key={position.id} className="grid gap-3 rounded-xl border border-line p-4 sm:grid-cols-[1fr_auto_auto] sm:items-center">
                    <div><p className="m-0 text-sm font-semibold">{position.instrument.name}</p><p className="mb-0 mt-1 text-xs text-ink-600">{position.instrument.canonical_code}</p></div>
                    <div className="text-sm sm:text-right"><p className="m-0 text-ink-600">持仓</p><p className="mb-0 mt-1 font-semibold">{Number(position.quantity).toLocaleString("zh-CN")} 股/份</p></div>
                    <div className="text-sm sm:min-w-28 sm:text-right"><p className="m-0 text-ink-600">平均成本</p><p className="mb-0 mt-1 font-semibold">{cny.format(Number(position.average_cost))}</p></div>
                  </Link>
                ))}
              </div>
            ) : <p className="mb-0 mt-5 rounded-xl bg-canvas p-4 text-sm text-ink-600">账户尚无持仓。存入资金不会自动生成证券资产。</p>}
          </section>
        ))}
      </div>
      {showAccount && <Modal title="创建人民币账户" onClose={() => setShowAccount(false)}><AccountForm onClose={() => setShowAccount(false)} /></Modal>}
      {tradeAccount && <Modal title={`记录成交 · ${tradeAccount.name}`} onClose={() => setTradeAccount(null)}><TradeForm account={tradeAccount} onClose={() => setTradeAccount(null)} /></Modal>}
    </>
  );
}
