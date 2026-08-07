export type Exchange = "SSE" | "SZSE";
export type SecurityType = "STOCK" | "ETF";
export type Board = "MAIN" | "CHINEXT" | "STAR";
export type InstrumentStatus = "LISTED" | "SUSPENDED" | "DELISTED";
export type WatchStatus = "WATCHING" | "RESEARCHING" | "READY" | "PAUSED";

export interface Instrument {
  id: string;
  exchange: Exchange;
  symbol: string;
  canonical_code: string;
  name: string;
  security_type: SecurityType;
  board: Board;
  status: InstrumentStatus;
  currency: string;
  lot_size: number;
  price_tick: string;
  is_st: boolean;
  listed_on: string | null;
  delisted_on: string | null;
  source: string;
  source_updated_at: string | null;
}

export interface WatchlistItem {
  id: string;
  status: WatchStatus;
  tags: string[];
  note: string | null;
  sort_order: number;
  version: number;
  created_at: string;
  updated_at: string;
  instrument: Instrument;
}

export interface InstrumentDetail extends Instrument {
  watchlist: WatchlistItem | null;
}
