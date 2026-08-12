export type HorizonStatus = "COMPLETE" | "PENDING" | "MISSING";

export type HorizonResult = {
  status: HorizonStatus;
  target_date: string | null;
  stock_close: string | null;
  stock_return: string | null;
  benchmark_start_close: string | null;
  benchmark_close: string | null;
  benchmark_return: string | null;
  excess_return: string | null;
};

export type TradeResult = {
  trade_id: string;
  account_id: string;
  account_name: string;
  instrument: { id: string; name: string; canonical_code: string };
  executed_at: string;
  trade_date: string;
  side: "BUY" | "SELL";
  price: string;
  quantity: string;
  total_fees: string;
  source: string;
  external_ref: string | null;
  reversed: boolean;
  reversed_at: string | null;
  cycle_id: string | null;
  horizons: Record<"5" | "20" | "60", HorizonResult>;
  buy_drawdown: {
    status: HorizonStatus | "PARTIAL";
    observed_days: number;
    low_price: string | null;
    low_date: string | null;
    drawdown: string | null;
  } | null;
  sell_path: {
    status: HorizonStatus | "PARTIAL";
    observed_days: number;
    high_price: string | null;
    high_date: string | null;
    max_rise: string | null;
    low_price: string | null;
    low_date: string | null;
    max_decline: string | null;
  } | null;
  system_tags: string[];
  manual_tags: string[];
  annotation_version: number;
  evidence_status: HorizonStatus;
};

export type TradeResultList = {
  benchmark: { code: string; name: string };
  items: TradeResult[];
  next_cursor: string | null;
};

export type RatioMetric = { numerator: number; denominator: number; ratio: string | null };
export type TradeResultSummary = {
  benchmark: { code: string; name: string };
  period: { mode: "WINDOW" | "CUSTOM"; window_days: number; date_from: string; date_to: string };
  trade_count: number;
  result_metrics: {
    outperformed_20d: RatioMetric;
    average_buy_drawdown: { sample_count: number; value: string | null };
    sell_continued_rise: RatioMetric;
  };
  process_metrics: {
    plan_linked: RatioMetric;
    pre_action_confirmed: RatioMetric;
    execution_consistent: RatioMetric;
  };
  evidence_counts: { complete: number; pending: number; missing: number };
  system_tags: { tag: string; count: number }[];
  manual_tags: { tag: string; count: number }[];
};

export type ProcessEvidenceItem = {
  status: "PRESENT" | "MISSING" | "PASS" | "FAIL" | "NOT_EVALUABLE";
  record_id: string | null;
  reason: string | null;
};

export type TradeEvidence = {
  benchmark: { code: string; name: string };
  result: TradeResult;
  formulas: Record<string, string>;
  data_sources: Record<string, string[]>;
  links: { kind: string; id: string; label: string; occurred_at: string | null }[];
  process_evidence: {
    judgment: ProcessEvidenceItem;
    valuation: ProcessEvidenceItem;
    plan: ProcessEvidenceItem;
    confirmation: ProcessEvidenceItem;
    execution_consistency: ProcessEvidenceItem;
  };
};
