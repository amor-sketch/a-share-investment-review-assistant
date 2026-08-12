import {
  ArrowsLeftRight,
  Bank,
  ChartPieSlice,
  Coins,
  Database,
  HandCoins,
  Plus,
  Receipt,
  ShieldWarning,
  X,
  Wallet,
  WarningCircle,
} from "@phosphor-icons/react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router";

import { StockSearch } from "../../features/stocks/StockSearch";
import { ApiError, apiRequest } from "../../services/api";
import type { Instrument } from "../../types/market";

type AccountSummary = {
  cash: string;
  market_value: string;
  total_assets: string;
  cumulative_fees: string;
  cumulative_taxes: string;
  net_dividends: string;
  position_count: number;
  unknown_price_count: number;
  market_as_of: string | null;
  facts_status: "VERIFIED" | "PENDING" | "MISMATCH";
  facts_as_of: string | null;
  open_reconciliation_count: number;
};

type AccountPosition = {
  instrument: InstrumentRef;
  quantity: string;
  sellable_quantity: string;
  average_cost: string;
  total_cost: string;
  latest_price: string | null;
  market_value: string | null;
  unrealized_pnl: string | null;
  quote_status: string;
  quote_at: string | null;
  fallback: boolean;
};

type Account = {
  id: string;
  name: string;
  currency: string;
  status: string;
  cash: string;
  summary: AccountSummary;
  opening_snapshot: { id: string; as_of: string } | null;
  positions: AccountPosition[];
};

type InstrumentRef = {
  id: string;
  name: string;
  canonical_code: string;
};

type LedgerEntry = {
  id: string;
  account_id: string;
  trade_id: string | null;
  company_action_id: string | null;
  entry_type: string;
  amount: string;
  occurred_at: string;
  description: string;
  reversed: boolean;
  instrument: InstrumentRef | null;
};

type Trade = {
  id: string;
  account_id: string;
  trade_date: string;
  executed_at: string;
  side: string;
  source: string;
  price: string;
  quantity: string;
  gross_amount: string;
  commission: string;
  transfer_fee: string;
  stamp_duty: string;
  other_fee: string;
  total_fees: string;
  net_cash_amount: string;
  reversed: boolean;
  instrument: InstrumentRef;
};

type AccountFacts = {
  accounts: Account[];
  ledger_entries: LedgerEntry[];
  trades: Trade[];
  connections: {
    id: string;
    provider_name: string;
    display_name: string;
    status: string;
    last_synced_at: string | null;
  }[];
  sync_jobs: {
    id: string;
    status: string;
    imported_count: number;
    duplicate_count: number;
    error_message: string | null;
  }[];
  reconciliations: {
    id: string;
    issue_type: string;
    status: string;
    created_at: string;
  }[];
};

type FactTab = "all" | "trades" | "income";

const moneyFormatter = new Intl.NumberFormat("zh-CN", {
  style: "currency",
  currency: "CNY",
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

const dateTimeFormatter = new Intl.DateTimeFormat("zh-CN", {
  timeZone: "Asia/Shanghai",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  hour12: false,
});

const entryLabels: Record<string, string> = {
  DEPOSIT: "资金转入",
  WITHDRAWAL: "资金转出",
  TRADE_GROSS: "成交金额",
  COMMISSION: "交易佣金",
  TRANSFER_FEE: "过户费",
  STAMP_DUTY: "印花税",
  OTHER_FEE: "其他费用",
  DIVIDEND: "税后分红",
  REVERSAL: "事实冲正",
};

const sourceLabels: Record<string, string> = {
  MANUAL: "手工录入",
  CSV: "CSV 导入",
  BROKER: "券商同步",
};

const incomeAndFeeTypes = new Set([
  "DIVIDEND",
  "COMMISSION",
  "TRANSFER_FEE",
  "STAMP_DUTY",
  "OTHER_FEE",
]);

function money(value: string | null | undefined) {
  return value == null ? "数据不足" : moneyFormatter.format(Number(value));
}

function dateTime(value: string) {
  return dateTimeFormatter.format(new Date(value)).replaceAll("/", "-");
}

function amountClass(value: string) {
  return Number(value) > 0 ? "text-jade-700" : "text-ink-800";
}

function CreateAccountPanel({ close }: { close: () => void }) {
  const client = useQueryClient();
  const [error, setError] = useState("");
  const [stock, setStock] = useState<Instrument | null>(null);
  const [openingPositions, setOpeningPositions] = useState<
    { instrument: Instrument; quantity: string; sellable: string; cost: string }[]
  >([]);
  const create = useMutation({
    mutationFn: (body: Record<string, unknown>) =>
      apiRequest("/accounts", {
        method: "POST",
        headers: { "Idempotency-Key": crypto.randomUUID() },
        body: JSON.stringify(body),
      }),
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: ["account-facts"] });
      close();
    },
    onError: (caught) =>
      setError(caught instanceof ApiError ? caught.message : "账户创建失败，请稍后重试。"),
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    const values = new FormData(event.currentTarget);
    create.mutate({
      name: values.get("name"),
      opening_cash: values.get("opening_cash"),
      opening_as_of: `${values.get("opening_as_of")}T15:00:00+08:00`,
      opening_positions: openingPositions.map((item) => ({
        instrument_id: item.instrument.id,
        quantity: item.quantity,
        sellable_quantity: item.sellable,
        average_cost: item.cost,
      })),
      commission_rate: values.get("commission_rate"),
      minimum_commission: values.get("minimum_commission"),
    });
  }

  return (
    <section className="data-panel mb-4 p-4">
      <div className="panel-head -mx-4 -mt-4 mb-4">
        <h2 className="panel-title">创建人民币账户</h2>
        <button type="button" className="button-secondary min-h-8" onClick={close}>
          取消
        </button>
      </div>
      <form onSubmit={submit} className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <label className="text-xs text-slate-600">
          账户名称
          <input
            name="name"
            required
            maxLength={120}
            placeholder="例如：长期投资账户"
            className="field mt-1"
          />
        </label>
        <label className="text-xs text-slate-600">
          开户资金（元）
          <input
            name="opening_cash"
            required
            type="number"
            min="0"
            step="0.01"
            defaultValue="0"
            className="field mt-1"
          />
        </label>
        <label className="text-xs text-slate-600">
          期初快照日期
          <input
            name="opening_as_of"
            required
            type="date"
            defaultValue={new Date().toISOString().slice(0, 10)}
            className="field mt-1"
          />
        </label>
        <label className="text-xs text-slate-600">
          佣金率
          <input
            name="commission_rate"
            required
            type="number"
            min="0"
            max="1"
            step="0.00000001"
            defaultValue="0.0003"
            className="field mt-1"
          />
        </label>
        <label className="text-xs text-slate-600">
          最低佣金（元）
          <input
            name="minimum_commission"
            required
            type="number"
            min="0"
            step="0.01"
            defaultValue="5"
            className="field mt-1"
          />
        </label>
        <div className="rounded-lg border border-line bg-canvas p-3 sm:col-span-2 xl:col-span-4">
          <div className="grid gap-3 lg:grid-cols-[1.2fr_0.65fr_0.65fr_0.65fr_auto]">
            <StockSearch
              placeholder="搜索已有持仓股票"
              onSelect={(item) => setStock(item)}
            />
            <input id="opening-quantity" className="field" type="number" min="1" step="1" placeholder="持仓股数" />
            <input id="opening-sellable" className="field" type="number" min="0" step="1" placeholder="可卖股数" />
            <input id="opening-cost" className="field" type="number" min="0" step="0.0001" placeholder="平均成本" />
            <button
              type="button"
              className="button-secondary"
              disabled={!stock}
              onClick={() => {
                const quantity = (document.getElementById("opening-quantity") as HTMLInputElement)?.value;
                const sellable = (document.getElementById("opening-sellable") as HTMLInputElement)?.value;
                const cost = (document.getElementById("opening-cost") as HTMLInputElement)?.value;
                if (!stock || !quantity || sellable === "" || cost === "") return;
                setOpeningPositions((items) => [
                  ...items.filter((item) => item.instrument.id !== stock.id),
                  { instrument: stock, quantity, sellable, cost },
                ]);
                setStock(null);
              }}
            >
              添加持仓
            </button>
          </div>
          {openingPositions.length > 0 && <div className="mt-3 grid gap-2">
            {openingPositions.map((item) => <div key={item.instrument.id} className="flex items-center gap-3 rounded-md bg-paper px-3 py-2 text-xs">
              <strong>{item.instrument.name}</strong><span>{item.instrument.canonical_code}</span><span className="ml-auto">{item.quantity}股 · 可卖{item.sellable}股 · 成本{item.cost}</span>
              <button type="button" className="icon-button" aria-label="移除期初持仓" onClick={() => setOpeningPositions((items) => items.filter((row) => row.instrument.id !== item.instrument.id))}><X size={14} /></button>
            </div>)}
          </div>}
        </div>
        <div className="sm:col-span-2 xl:col-span-4">
          <p className="mb-3 mt-0 text-[11px] text-slate-500">
            期初现金和持仓会作为不可变账户基线，不会伪造成历史买入成交。
          </p>
          {error && (
            <p role="alert" className="mb-3 text-xs text-red-700">
              {error}
            </p>
          )}
          <button type="submit" className="button-primary" disabled={create.isPending}>
            {create.isPending ? "正在创建" : "确认创建账户"}
          </button>
        </div>
      </form>
    </section>
  );
}

type FactAction = "trade" | "cash" | "company" | "verify";

function ManualFactPanel({
  account,
  action,
  close,
}: {
  account: Account;
  action: FactAction;
  close: () => void;
}) {
  const client = useQueryClient();
  const [stock, setStock] = useState<Instrument | null>(null);
  const [error, setError] = useState("");
  const [preview, setPreview] = useState<{
    status: string;
    difference_count: number;
    differences: { kind: string; instrument_name: string | null; system_value: string; reported_value: string }[];
  } | null>(null);
  const refresh = async () => {
    await client.invalidateQueries({ queryKey: ["account-facts"] });
    await client.invalidateQueries({ queryKey: ["war-room"] });
    await client.invalidateQueries({ queryKey: ["risk"] });
    await client.invalidateQueries({ queryKey: ["today"] });
  };
  const write = useMutation({
    mutationFn: ({ path, body }: { path: string; body: Record<string, unknown> }) =>
      apiRequest(path, {
        method: "POST",
        headers: { "Idempotency-Key": crypto.randomUUID() },
        body: JSON.stringify(body),
      }),
    onSuccess: async () => {
      await refresh();
      close();
    },
    onError: (caught) => setError(caught instanceof ApiError ? caught.message : "保存失败"),
  });
  const verifyPreview = useMutation({
    mutationFn: (body: Record<string, unknown>) => apiRequest<typeof preview>(`/accounts/${account.id}/verifications/preview`, { method: "POST", body: JSON.stringify(body) }),
    onSuccess: (data) => setPreview(data),
    onError: (caught) => setError(caught instanceof ApiError ? caught.message : "核对预检失败"),
  });
  const [verificationBody, setVerificationBody] = useState<Record<string, unknown> | null>(null);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    const values = new FormData(event.currentTarget);
    const occurredAt = new Date(String(values.get("occurred_at"))).toISOString();
    if (action === "trade") {
      if (!stock) return setError("请选择股票");
      write.mutate({
        path: `/accounts/${account.id}/trades`,
        body: {
          instrument_id: stock.id,
          side: values.get("side"),
          source: "MANUAL",
          executed_at: occurredAt,
          price: values.get("price"),
          quantity: values.get("quantity"),
          fee_mode: "ACTUAL",
          commission: values.get("commission") || "0",
          transfer_fee: values.get("transfer_fee") || "0",
          stamp_duty: values.get("stamp_duty") || "0",
          other_fee: values.get("other_fee") || "0",
          note: values.get("note") || null,
        },
      });
    } else if (action === "cash") {
      write.mutate({
        path: `/accounts/${account.id}/cash-entries`,
        body: {
          entry_type: values.get("entry_type"),
          amount: values.get("amount"),
          occurred_at: occurredAt,
          description: values.get("description"),
        },
      });
    } else if (action === "company") {
      if (!stock) return setError("请选择股票");
      const actionType = String(values.get("action_type"));
      write.mutate({
        path: `/accounts/${account.id}/company-actions`,
        body: {
          instrument_id: stock.id,
          action_type: actionType,
          effective_at: occurredAt,
          cash_amount: actionType === "CASH_DIVIDEND" ? values.get("amount") : "0",
          share_quantity: actionType === "CASH_DIVIDEND" ? "0" : values.get("amount"),
          note: values.get("description") || null,
        },
      });
    } else {
      const body = {
        as_of: occurredAt,
        reported_cash: values.get("reported_cash"),
        positions: account.positions.map((position) => ({
          instrument_id: position.instrument.id,
          quantity: values.get(`quantity-${position.instrument.id}`),
          sellable_quantity: values.get(`sellable-${position.instrument.id}`),
          average_cost: values.get(`cost-${position.instrument.id}`) || null,
        })),
      };
      setVerificationBody(body);
      verifyPreview.mutate(body);
    }
  }

  const titles: Record<FactAction, string> = {
    trade: "录入真实成交",
    cash: "录入资金变化",
    company: "录入分红或公司行动",
    verify: "核对券商账户",
  };
  return <section className="data-panel mb-4 p-4">
    <div className="panel-head -mx-4 -mt-4 mb-4"><h2 className="panel-title">{titles[action]}</h2><button type="button" className="button-secondary" onClick={close}>取消</button></div>
    <form onSubmit={submit} className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
      {(action === "trade" || action === "company") && <div className="md:col-span-2 xl:col-span-4"><StockSearch placeholder="搜索股票" onSelect={setStock} />{stock && <p className="mb-0 mt-2 text-xs font-semibold text-ink-800">已选择：{stock.name} · {stock.canonical_code}</p>}</div>}
      {action === "trade" && <>
        <label className="text-xs text-ink-600">方向<select name="side" className="field mt-1"><option value="BUY">买入</option><option value="SELL">卖出</option></select></label>
        <NumberField name="price" label="成交价" step="0.001" />
        <NumberField name="quantity" label="成交股数" step="1" />
        <NumberField name="commission" label="佣金" step="0.01" defaultValue="0" />
        <NumberField name="transfer_fee" label="过户费" step="0.01" defaultValue="0" />
        <NumberField name="stamp_duty" label="印花税" step="0.01" defaultValue="0" />
        <NumberField name="other_fee" label="其他费用" step="0.01" defaultValue="0" />
      </>}
      {action === "cash" && <><label className="text-xs text-ink-600">类型<select name="entry_type" className="field mt-1"><option value="DEPOSIT">资金转入</option><option value="WITHDRAWAL">资金转出</option></select></label><NumberField name="amount" label="金额" step="0.01" /></>}
      {action === "company" && <><label className="text-xs text-ink-600">类型<select name="action_type" className="field mt-1"><option value="CASH_DIVIDEND">现金分红（税后）</option><option value="STOCK_DIVIDEND">送股</option><option value="SPLIT">拆分/转增</option></select></label><NumberField name="amount" label="现金金额或新增股数" step="0.01" /></>}
      {action === "verify" && <>
        <NumberField name="reported_cash" label="券商显示现金" step="0.01" defaultValue={account.summary.cash} />
        <div className="md:col-span-2 xl:col-span-4 overflow-x-auto"><table className="dense-table"><thead><tr><th>股票</th><th>券商持仓股数</th><th>券商可卖股数</th><th>券商平均成本</th></tr></thead><tbody>{account.positions.map((position) => <tr key={position.instrument.id}><td><strong>{position.instrument.name}</strong><small className="ml-2">{position.instrument.canonical_code}</small></td><td><input name={`quantity-${position.instrument.id}`} className="field" type="number" min="0" step="1" defaultValue={position.quantity} /></td><td><input name={`sellable-${position.instrument.id}`} className="field" type="number" min="0" step="1" defaultValue={position.sellable_quantity} /></td><td><input name={`cost-${position.instrument.id}`} className="field" type="number" min="0" step="0.0001" defaultValue={position.average_cost} /></td></tr>)}</tbody></table></div>
      </>}
      <label className="text-xs text-ink-600">发生/核对时间<input name="occurred_at" required type="datetime-local" className="field mt-1" defaultValue={new Date(Date.now() - new Date().getTimezoneOffset() * 60_000).toISOString().slice(0, 16)} /></label>
      {action !== "verify" && <label className="text-xs text-ink-600 md:col-span-2">说明<input name={action === "trade" ? "note" : "description"} required={action !== "trade"} className="field mt-1" placeholder="记录券商成交单号、原因或核对说明" /></label>}
      <div className="md:col-span-2 xl:col-span-4">{error && <p className="form-error">{error}</p>}<button className="button-primary" disabled={write.isPending || verifyPreview.isPending}>{action === "verify" ? "预检差异" : "确认写入事实"}</button></div>
    </form>
    {preview && <div className="mt-4 rounded-lg border border-line bg-canvas p-4"><h3 className="m-0 text-sm font-semibold">{preview.status === "VERIFIED" ? "账户完全一致" : `发现 ${preview.difference_count} 项差异`}</h3>{preview.differences.map((item, index) => <p key={`${item.kind}-${index}`} className="mb-0 mt-2 text-xs text-ink-700">{item.instrument_name ?? "现金"}：系统 {item.system_value} / 券商 {item.reported_value}</p>)}<button type="button" className="button-primary mt-4" onClick={() => verificationBody && write.mutate({ path: `/accounts/${account.id}/verifications`, body: verificationBody })}>保存核对结果（不覆盖持仓）</button></div>}
  </section>;
}

function NumberField({ name, label, step, defaultValue }: { name: string; label: string; step: string; defaultValue?: string }) {
  return <label className="text-xs text-ink-600">{label}<input name={name} required type="number" min="0" step={step} defaultValue={defaultValue} className="field mt-1" /></label>;
}

function MetricStrip({ account }: { account: Account }) {
  const metrics = [
    {
      label: "现金",
      value: account.summary.cash,
      note: "已入账现金余额",
      icon: Wallet,
    },
    {
      label: "持仓市值",
      value: account.summary.market_value,
      note: `${account.summary.position_count} 个持仓`,
      icon: ChartPieSlice,
    },
    {
      label: "总资产",
      value: account.summary.total_assets,
      note: account.summary.unknown_price_count
        ? `${account.summary.unknown_price_count} 个持仓缺少价格`
        : `行情截至 ${account.summary.market_as_of ?? "暂无"}`,
      icon: Bank,
    },
    {
      label: "累计手续费",
      value: account.summary.cumulative_fees,
      note: "佣金、过户费与其他费用",
      icon: Receipt,
    },
    {
      label: "累计税后分红",
      value: account.summary.net_dividends,
      note: "按实际入账净额累计",
      icon: HandCoins,
    },
  ];

  return (
    <section className="grid gap-px overflow-hidden rounded-xl border border-line bg-line shadow-soft sm:grid-cols-2 xl:grid-cols-5">
      {metrics.map((item) => {
        const Icon = item.icon;
        return (
          <div className="min-h-28 bg-paper p-4" key={item.label}>
            <div className="flex items-center gap-2 text-ink-600">
              <Icon size={17} weight="regular" aria-hidden="true" />
              <p className="m-0 text-[11px] font-medium">{item.label}</p>
            </div>
            <p className="mb-0 mt-3 font-mono text-xl font-semibold tracking-tight text-ink-950">
              {money(item.value)}
            </p>
            <p className="mb-0 mt-2 text-[10px] text-slate-500">{item.note}</p>
          </div>
        );
      })}
    </section>
  );
}

function EmptyRows({ label }: { label: string }) {
  return (
    <div className="empty-state">
      <Coins className="mx-auto mb-2 text-slate-400" size={24} aria-hidden="true" />
      当前账户暂无{label}
    </div>
  );
}

function LedgerRows({ entries }: { entries: LedgerEntry[] }) {
  if (!entries.length) return <EmptyRows label="流水" />;
  return (
    <>
      <div className="hidden overflow-x-auto md:block">
        <table className="dense-table">
          <thead>
            <tr>
              <th>发生时间</th>
              <th>类型</th>
              <th>股票</th>
              <th>说明</th>
              <th>状态</th>
              <th className="text-right">金额</th>
            </tr>
          </thead>
          <tbody>
            {entries.map((entry) => (
              <tr key={entry.id}>
                <td className="font-mono text-[11px]">{dateTime(entry.occurred_at)}</td>
                <td>{entryLabels[entry.entry_type] ?? entry.entry_type}</td>
                <td>
                  {entry.instrument ? (
                    <Link
                      to={`/tools/stocks/${entry.instrument.id}`}
                      className="font-semibold hover:text-jade-700"
                    >
                      {entry.instrument.name}
                      <span className="ml-2 font-mono text-[10px] text-slate-400">
                        {entry.instrument.canonical_code}
                      </span>
                    </Link>
                  ) : (
                    <span className="text-slate-400">现金账户</span>
                  )}
                </td>
                <td className="max-w-md truncate text-slate-600">{entry.description}</td>
                <td>
                  <span className={entry.reversed ? "status-chip status-red" : "status-chip"}>
                    {entry.reversed ? "已冲正" : "已入账"}
                  </span>
                </td>
                <td className={`num font-semibold ${amountClass(entry.amount)}`}>
                  {money(entry.amount)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="divide-y divide-slate-100 md:hidden">
        {entries.map((entry) => (
          <article className="p-4" key={entry.id}>
            <div className="flex items-start justify-between gap-3">
              <div>
                <p className="m-0 text-xs font-semibold">
                  {entryLabels[entry.entry_type] ?? entry.entry_type}
                </p>
                <p className="mb-0 mt-1 text-[11px] text-slate-500">
                  {entry.instrument?.name ?? "现金账户"} / {dateTime(entry.occurred_at)}
                </p>
              </div>
              <p className={`m-0 font-mono text-sm font-semibold ${amountClass(entry.amount)}`}>
                {money(entry.amount)}
              </p>
            </div>
            <p className="mb-0 mt-2 text-xs text-slate-600">{entry.description}</p>
          </article>
        ))}
      </div>
    </>
  );
}

function TradeRows({ trades }: { trades: Trade[] }) {
  if (!trades.length) return <EmptyRows label="买卖成交" />;
  return (
    <>
      <div className="hidden overflow-x-auto md:block">
        <table className="dense-table">
          <thead>
            <tr>
              <th>成交时间</th>
              <th>证券</th>
              <th>方向</th>
              <th className="text-right">成交价</th>
              <th className="text-right">数量</th>
              <th className="text-right">成交额</th>
              <th className="text-right">费用与税</th>
              <th className="text-right">现金影响</th>
              <th>来源</th>
            </tr>
          </thead>
          <tbody>
            {trades.map((trade) => (
              <tr className={trade.reversed ? "bg-slate-50 text-slate-600 line-through" : ""} key={trade.id}>
                <td className="font-mono text-[11px]">{dateTime(trade.executed_at)}</td>
                <td>
                  <Link
                    to={`/tools/stocks/${trade.instrument.id}`}
                    className="font-semibold hover:text-jade-700"
                  >
                    {trade.instrument.name}
                    <span className="ml-2 font-mono text-[10px] text-slate-400">
                      {trade.instrument.canonical_code}
                    </span>
                  </Link>
                </td>
                <td>
                  <span className={trade.side === "BUY" ? "status-chip status-red" : "status-chip"}>
                    {trade.side === "BUY" ? "买入" : "卖出"}
                  </span>
                </td>
                <td className="num">{money(trade.price)}</td>
                <td className="num">{Number(trade.quantity).toLocaleString("zh-CN")}</td>
                <td className="num">{money(trade.gross_amount)}</td>
                <td className="num">{money(trade.total_fees)}</td>
                <td className={`num font-semibold ${amountClass(trade.net_cash_amount)}`}>
                  {money(trade.net_cash_amount)}
                </td>
                <td>
                  {trade.reversed ? "已冲正" : sourceLabels[trade.source] ?? trade.source}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="divide-y divide-slate-100 md:hidden">
        {trades.map((trade) => (
          <article className={trade.reversed ? "bg-slate-50 p-4 text-slate-600 line-through" : "p-4"} key={trade.id}>
            <div className="flex items-start justify-between gap-3">
              <div>
                <p className="m-0 text-xs font-semibold">
                  {trade.instrument.name}
                  <span className="ml-2 font-normal text-slate-500">
                    {trade.side === "BUY" ? "买入" : "卖出"}
                  </span>
                </p>
                <p className="mb-0 mt-1 font-mono text-[11px] text-slate-500">
                  {dateTime(trade.executed_at)}
                </p>
              </div>
              <p className={`m-0 font-mono text-sm font-semibold ${amountClass(trade.net_cash_amount)}`}>
                {money(trade.net_cash_amount)}
              </p>
            </div>
            <div className="mt-3 grid grid-cols-3 gap-2 text-[11px] text-slate-600">
              <span>价格 {money(trade.price)}</span>
              <span>数量 {Number(trade.quantity).toLocaleString("zh-CN")}</span>
              <span>费用 {money(trade.total_fees)}</span>
            </div>
          </article>
        ))}
      </div>
    </>
  );
}

function FactTabs({
  active,
  setActive,
  ledger,
  trades,
}: {
  active: FactTab;
  setActive: (tab: FactTab) => void;
  ledger: LedgerEntry[];
  trades: Trade[];
}) {
  const incomeAndFees = ledger.filter((entry) => incomeAndFeeTypes.has(entry.entry_type));
  const tabs: { key: FactTab; label: string; count: number }[] = [
    { key: "all", label: "全部流水", count: ledger.length },
    { key: "trades", label: "买卖成交", count: trades.length },
    { key: "income", label: "分红与税费", count: incomeAndFees.length },
  ];

  return (
    <section className="data-panel mt-4">
      <div
        className="flex min-h-12 gap-1 overflow-x-auto border-b border-line bg-slate-50 px-2 pt-2"
        role="tablist"
        aria-label="账户事实分类"
      >
        {tabs.map((tab) => (
          <button
            key={tab.key}
            type="button"
            role="tab"
            aria-selected={active === tab.key}
            className={`min-h-10 whitespace-nowrap border-b-2 px-4 text-xs font-semibold transition-colors ${
              active === tab.key
                ? "border-jade-700 bg-paper text-jade-700"
                : "border-transparent text-slate-500 hover:text-ink-800"
            }`}
            onClick={() => setActive(tab.key)}
          >
            {tab.label}
            <span className="ml-2 font-mono text-[10px]">{tab.count}</span>
          </button>
        ))}
      </div>
      <div role="tabpanel">
        {active === "all" && <LedgerRows entries={ledger} />}
        {active === "trades" && <TradeRows trades={trades} />}
        {active === "income" && <LedgerRows entries={incomeAndFees} />}
      </div>
    </section>
  );
}

export function AccountFactsPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [creating, setCreating] = useState(false);
  const [factAction, setFactAction] = useState<FactAction | null>(null);
  const [activeTab, setActiveTab] = useState<FactTab>("all");
  const [selectedAccountId, setSelectedAccountId] = useState("");
  const query = useQuery({
    queryKey: ["account-facts"],
    queryFn: () => apiRequest<AccountFacts>("/account-facts"),
  });

  useEffect(() => {
    if (!selectedAccountId && query.data?.accounts[0]) {
      setSelectedAccountId(query.data.accounts[0].id);
    }
  }, [query.data, selectedAccountId]);

  useEffect(() => {
    const requested = searchParams.get("action");
    if (
      selectedAccountId
      && (requested === "trade" || requested === "cash" || requested === "company" || requested === "verify")
    ) {
      setFactAction(requested);
      setSearchParams({}, { replace: true });
    }
  }, [searchParams, selectedAccountId, setSearchParams]);

  const selectedAccount = query.data?.accounts.find((item) => item.id === selectedAccountId);
  const ledger = useMemo(
    () =>
      query.data?.ledger_entries.filter((item) => item.account_id === selectedAccountId) ?? [],
    [query.data, selectedAccountId],
  );
  const trades = useMemo(
    () => query.data?.trades.filter((item) => item.account_id === selectedAccountId) ?? [],
    [query.data, selectedAccountId],
  );

  return (
    <>
      <header className="mb-5 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="page-title">账户事实</h1>
          <p className="page-subtitle">
            现金、持仓、成交、费用和分红都来自不可覆盖的账户记录。
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            className="button-secondary"
            onClick={() => setCreating((value) => !value)}
          >
            <Plus size={15} aria-hidden="true" />
            创建账户
          </button>
          <Link className="button-primary" to="/imports">
            <Database size={15} aria-hidden="true" />
            导入 CSV
          </Link>
        </div>
      </header>

      {creating && <CreateAccountPanel close={() => setCreating(false)} />}
      {factAction && selectedAccount && <ManualFactPanel account={selectedAccount} action={factAction} close={() => setFactAction(null)} />}

      {query.isLoading && (
        <div className="space-y-4" aria-label="正在读取账户事实">
          <div className="h-16 animate-pulse rounded-xl bg-slate-100" />
          <div className="h-28 animate-pulse rounded-xl bg-slate-100" />
          <div className="h-80 animate-pulse rounded-xl bg-slate-100" />
        </div>
      )}
      {query.isError && (
        <div className="data-panel empty-state text-red-700" role="alert">
          <WarningCircle className="mx-auto mb-2" size={24} aria-hidden="true" />
          账户事实暂时无法读取，请稍后重试。
        </div>
      )}
      {query.data && query.data.accounts.length === 0 && (
        <div className="data-panel empty-state">
          <Wallet className="mx-auto mb-3 text-slate-400" size={28} aria-hidden="true" />
          <p className="m-0">尚未创建人民币账户</p>
          <button
            type="button"
            className="button-primary mt-4"
            onClick={() => setCreating(true)}
          >
            <Plus size={15} aria-hidden="true" />
            创建第一个账户
          </button>
        </div>
      )}
      {query.data && selectedAccount && (
        <>
          <section className="mb-3 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line bg-paper px-4 py-3">
            <div className="flex items-center gap-3">
              <Bank className="text-jade-700" size={20} aria-hidden="true" />
              <div>
                <label className="block text-[10px] text-slate-500" htmlFor="account-facts-account">
                  当前账户
                </label>
                <select
                  id="account-facts-account"
                  className="mt-0.5 bg-transparent text-sm font-semibold text-ink-950 outline-none"
                  value={selectedAccountId}
                  onChange={(event) => setSelectedAccountId(event.target.value)}
                >
                  {query.data.accounts.map((account) => (
                    <option value={account.id} key={account.id}>
                      {account.name}
                    </option>
                  ))}
                </select>
              </div>
            </div>
            <div className="flex items-center gap-2 text-[11px] text-slate-500">
              <span className="status-chip">{selectedAccount.currency}</span>
              <span className={selectedAccount.summary.facts_status === "VERIFIED" ? "status-chip" : "status-chip status-red"}>
                {selectedAccount.summary.facts_status === "VERIFIED" ? "已核对" : selectedAccount.summary.facts_status === "MISMATCH" ? "有差异" : "待核对"}
              </span>
            </div>
          </section>

          <section className="mb-4 grid gap-2 sm:grid-cols-2 xl:grid-cols-4">
            <button type="button" className="button-primary justify-center" onClick={() => setFactAction("trade")}>录入买卖成交</button>
            <button type="button" className="button-secondary justify-center" onClick={() => setFactAction("cash")}>录入资金变化</button>
            <button type="button" className="button-secondary justify-center" onClick={() => setFactAction("company")}>分红与公司行动</button>
            <button type="button" className="button-secondary justify-center" onClick={() => setFactAction("verify")}>核对券商账户</button>
          </section>

          <MetricStrip account={selectedAccount} />
          <section className="data-panel mt-4">
            <div className="panel-head"><div><h2 className="panel-title">当前持仓事实</h2><p className="m-0 text-[11px] text-ink-600">数量来自手工账户事实，市值使用最新行情；两者时间分别标注。</p></div></div>
            {selectedAccount.positions.length ? <div className="overflow-x-auto"><table className="dense-table"><thead><tr><th>股票</th><th className="text-right">持仓/可卖</th><th className="text-right">平均成本</th><th className="text-right">最新价格</th><th className="text-right">持仓市值</th><th className="text-right">浮动盈亏</th><th>数据状态</th></tr></thead><tbody>{selectedAccount.positions.map((position) => <tr key={position.instrument.id}><td><Link to={`/tools/stocks/${position.instrument.id}`} className="font-semibold">{position.instrument.name}<small className="ml-2 font-mono text-ink-600">{position.instrument.canonical_code}</small></Link></td><td className="num">{Number(position.quantity).toLocaleString("zh-CN")} / {Number(position.sellable_quantity).toLocaleString("zh-CN")}</td><td className="num">{money(position.average_cost)}</td><td className="num">{money(position.latest_price)}</td><td className="num font-semibold">{money(position.market_value)}</td><td className={`num font-semibold ${amountClass(position.unrealized_pnl ?? "0")}`}>{money(position.unrealized_pnl)}</td><td><span className={position.fallback ? "status-chip status-red" : "status-chip"}>{position.fallback ? "日线回退" : position.quote_status === "LIVE" ? "实时行情" : "已收盘"}</span></td></tr>)}</tbody></table></div> : <EmptyRows label="持仓" />}
          </section>
          <FactTabs
            active={activeTab}
            setActive={setActiveTab}
            ledger={ledger}
            trades={trades}
          />

          <section className="mt-4 grid gap-px overflow-hidden rounded-xl border border-line bg-line sm:grid-cols-2">
            <div className="flex items-center gap-3 bg-paper p-4"><ArrowsLeftRight className="text-jade-700" size={19} /><div><p className="m-0 text-[11px] text-ink-600">账户维护方式</p><p className="mb-0 mt-1 text-sm font-semibold">手工事实 + 每周核对</p></div></div>
            <div className="flex items-center gap-3 bg-paper p-4">
              <ShieldWarning className="text-jade-700" size={19} aria-hidden="true" />
              <div>
                <p className="m-0 text-[11px] text-slate-500">待处理对账差异</p>
                <p className="mb-0 mt-1 font-mono text-sm font-semibold">
                  {query.data.reconciliations.filter((item) => item.status === "OPEN").length}
                </p>
              </div>
            </div>
            {query.data.connections.length > 0 && <div className="flex items-center gap-3 bg-paper p-4"><Database className="text-jade-700" size={19} /><div><p className="m-0 text-[11px] text-ink-600">已配置正式只读连接器</p><p className="mb-0 mt-1 font-mono text-sm font-semibold">{query.data.connections.length}</p></div></div>}
          </section>
        </>
      )}
    </>
  );
}
