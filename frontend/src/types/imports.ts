export type ImportRow = {
  id: string;
  row_no: number;
  raw_data: Record<string, string>;
  normalized_data: Record<string, string>;
  status: "VALID" | "DUPLICATE" | "ERROR" | "IMPORTED";
  error_message: string | null;
  trade_id: string | null;
};

export type ImportJob = {
  id: string;
  account_id: string;
  filename: string;
  status: "UPLOADED" | "PREVIEWED" | "CONFIRMED" | "COMPLETED" | "FAILED";
  source_headers: string[];
  column_mapping: Record<string, string>;
  total_rows: number;
  valid_rows: number;
  duplicate_rows: number;
  error_rows: number;
  imported_rows: number;
  error_summary: string | null;
  created_at: string;
  updated_at: string;
  rows: ImportRow[];
};
