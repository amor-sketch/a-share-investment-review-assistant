import type { Instrument } from "./market";

export interface JudgmentVersion {
  id: string;
  version_no: number;
  thesis: string;
  evidence_for: string;
  evidence_against: string;
  invalidation_conditions: string;
  confidence: number;
  next_review_at: string;
  change_reason: string | null;
  created_at: string;
}

export interface Judgment {
  id: string;
  instrument_id: string;
  thesis: string;
  evidence_for: string;
  evidence_against: string;
  invalidation_conditions: string;
  confidence: number | null;
  next_review_at: string | null;
  draft_version: number;
  published_version_count: number;
  last_published_draft_version: number;
  updated_at: string;
  versions: JudgmentVersion[];
}

export type PlanAction = "BUY" | "SELL";
export type TriggerKind =
  | "MANUAL"
  | "PRICE_AT_OR_BELOW"
  | "PRICE_AT_OR_ABOVE";
export type PlanStatus = "ACTIVE" | "TRIGGERED" | "EXPIRED" | "CANCELLED";
export type PlanVersionStatus =
  | "ACTIVE"
  | "SUPERSEDED"
  | "TRIGGERED"
  | "EXPIRED"
  | "CANCELLED";

export interface PlanVersion {
  id: string;
  version_no: number;
  status: PlanVersionStatus;
  action: PlanAction;
  trigger_kind: TriggerKind;
  trigger_price: string | null;
  planned_quantity: string | null;
  rationale: string;
  preconditions: string;
  risk_controls: string;
  valid_from: string;
  valid_until: string;
  change_reason: string | null;
  superseded_at: string | null;
  created_at: string;
}

export interface ActionPlan {
  id: string;
  instrument_id: string;
  status: PlanStatus;
  current_version: number;
  created_at: string;
  updated_at: string;
  current: PlanVersion;
  versions: PlanVersion[];
}

export interface PlanTrigger {
  id: string;
  instrument_id: string;
  plan_id: string;
  plan_version_id: string;
  source: "MANUAL" | "SYSTEM";
  status: "OPEN" | "CONFIRMED" | "DISMISSED";
  observed_price: string | null;
  triggered_at: string;
  instrument: Instrument;
  plan_version: PlanVersion;
}

export interface ReviewTask {
  id: string;
  instrument_id: string;
  judgment_version_id: string;
  status: "PENDING" | "COMPLETED" | "CANCELLED";
  due_at: string;
  instrument: Instrument;
}

export interface TodayData {
  review_tasks: ReviewTask[];
  open_triggers: PlanTrigger[];
  expiring_plans: ActionPlan[];
  pending_investment_reviews: {
    id: string;
    instrument_id: string;
    cycle_no: number;
    closed_at: string;
    instrument: Instrument;
  }[];
}
