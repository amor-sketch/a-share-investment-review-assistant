export type BrokerConnection = {
  id: string;
  account_id: string;
  provider: "GENERIC_READ_ONLY";
  display_name: string;
  base_url: string;
  credential_hint: string;
  status: "ACTIVE" | "DISCONNECTED" | "ERROR";
  last_checked_at: string | null;
  last_synced_at: string | null;
  last_error: string | null;
  version: number;
  created_at: string;
  updated_at: string;
};

export type BrokerSyncJob = {
  id: string;
  connection_id: string;
  status: "PENDING" | "RUNNING" | "SUCCEEDED" | "FAILED";
  imported_count: number;
  duplicate_count: number;
  error_message: string | null;
  created_at: string;
};
