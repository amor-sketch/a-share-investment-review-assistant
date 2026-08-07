import type { Instrument } from "./market";

export type ReviewVersion = {
  id: string;
  version_no: number;
  plan_adherence: number;
  outcome_summary: string;
  what_worked: string;
  what_failed: string;
  lessons: string;
  next_rules: string[];
  change_reason: string | null;
  created_at: string;
};

export type InvestmentReview = {
  id: string;
  cycle_id: string;
  status: "DRAFT" | "PUBLISHED";
  plan_adherence: number | null;
  outcome_summary: string;
  what_worked: string;
  what_failed: string;
  lessons: string;
  next_rules: string[];
  draft_version: number;
  published_version_count: number;
  last_published_draft_version: number;
  updated_at: string;
  versions: ReviewVersion[];
};

export type InvestmentCycle = {
  id: string;
  account_id: string;
  instrument_id: string;
  cycle_no: number;
  status: "OPEN" | "CLOSED" | "VOID";
  opened_at: string;
  closed_at: string | null;
  opening_trade_id: string;
  closing_trade_id: string | null;
  invested_cost: string;
  realized_pnl: string;
  dividend_income: string;
  version: number;
  instrument: Instrument;
  trades: { trade_id: string; executed_at: string }[];
  review: InvestmentReview | null;
};
