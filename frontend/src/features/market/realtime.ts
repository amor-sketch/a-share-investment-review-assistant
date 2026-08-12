import { useQuery } from "@tanstack/react-query";

import { apiRequest } from "../../services/api";

export type RealtimeQuote = {
  instrument_id: string;
  canonical_code: string;
  latest_price: string | null;
  previous_close: string | null;
  open_price: string | null;
  high_price: string | null;
  low_price: string | null;
  change_ratio: string | null;
  quote_at: string | null;
  received_at: string | null;
  market_date: string | null;
  source: string;
  status: "LIVE" | "CLOSED" | "STALE" | "MISSING";
  fallback: boolean;
};

export type MarketDataStatus = {
  provider: string;
  enabled: boolean;
  health: string;
  mode: string;
  refresh_seconds: number | null;
  monthly_data_cells: number;
  monthly_quota: number;
  usage_ratio: string;
  last_success_at: string | null;
  last_error: string | null;
};

export function useMarketStatus() {
  return useQuery({
    queryKey: ["market-data-status"],
    queryFn: () => apiRequest<MarketDataStatus>("/market-data/status"),
    refetchInterval: 60_000,
  });
}

export function useRealtimeQuotes(instrumentIds: string[]) {
  const ids = [...new Set(instrumentIds)].sort();
  return useQuery({
    queryKey: ["realtime-quotes", ids],
    queryFn: () =>
      apiRequest<RealtimeQuote[]>(
        `/market-data/quotes?instrument_ids=${encodeURIComponent(ids.join(","))}`,
      ),
    enabled: ids.length > 0,
    refetchInterval: 60_000,
  });
}
