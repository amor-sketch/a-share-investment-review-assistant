export interface AiGeneration {
  id: string;
  instrument_id: string | null;
  purpose: "EVIDENCE_REVIEW" | "REVIEW_DRAFT" | "QUESTION_LIST";
  provider: string;
  model: string;
  model_version: string | null;
  knowledge_cutoff: string | null;
  as_of: string;
  output: {
    summary?: string;
    evidence_for?: string[];
    evidence_against?: string[];
    uncertainties?: string[];
    questions?: string[];
  };
  sources: { id: string; title: string; url?: string; excerpt?: string }[];
  citations: { source_id: string; note?: string }[];
  status: "DRAFT" | "CONFIRMED" | "REJECTED";
  confirmed_at: string | null;
  rejected_at: string | null;
  created_at: string;
}
