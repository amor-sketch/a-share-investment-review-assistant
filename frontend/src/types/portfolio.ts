import type { Instrument } from "./market";

export type Position = {
  id: string;
  account_id: string;
  instrument_id: string;
  quantity: string;
  sellable_quantity: string;
  total_cost: string;
  average_cost: string;
  realized_pnl: string;
  dividend_income: string;
  version: number;
  instrument: Instrument;
};

export type Account = {
  id: string;
  name: string;
  currency: string;
  status: "ACTIVE" | "ARCHIVED";
  commission_rate: string;
  minimum_commission: string;
  version: number;
  cash_balance: string;
  positions: Position[];
  created_at: string;
  updated_at: string;
};
