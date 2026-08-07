export interface DataSourceConfig {
  id: string;
  provider: string;
  category: "MARKET" | "AI";
  enabled: boolean;
  base_url: string | null;
  model: string | null;
  has_secret: boolean;
  secret_hint: string | null;
  config: Record<string, unknown>;
  health: "DISABLED" | "READY" | "ERROR";
  last_checked_at: string | null;
  last_success_at: string | null;
  last_error: string | null;
  version: number;
  updated_at: string;
}

export interface MarketSyncJob {
  id: string;
  provider: string;
  kind: "INSTRUMENTS" | "CALENDAR" | "DAILY_BARS";
  status: "PENDING" | "RUNNING" | "SUCCEEDED" | "FAILED";
  start_date: string | null;
  end_date: string | null;
  result_counts: Record<string, number>;
  error_message: string | null;
  created_at: string;
}

export interface MarketRule {
  id: string;
  exchange: "SSE" | "SZSE";
  board: "MAIN" | "CHINEXT" | "STAR";
  security_type: "STOCK" | "ETF";
  risk_warning: boolean;
  listing_stage: "INITIAL" | "NORMAL";
  effective_from: string;
  effective_until: string | null;
  settlement_cycle: number;
  lot_size: number;
  price_tick: string;
  price_limit_ratio: string | null;
  source_url: string;
  version: number;
}
