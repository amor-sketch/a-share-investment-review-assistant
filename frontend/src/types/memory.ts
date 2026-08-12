export type MemoryNoteKind = "IDEA" | "QUESTION" | "OBSERVATION" | "TO_VERIFY";

export type TimelineEntry = {
  id: string;
  instrument_id: string;
  cycle_id: string | null;
  source_type: string;
  source_id: string;
  occurred_at: string;
  title: string;
  summary: string | null;
  source_label: string;
  note_kind: MemoryNoteKind | null;
  tags: string[];
  editable: boolean;
  version: number | null;
  archived: boolean;
};

export type TimelineResponse = {
  items: TimelineEntry[];
  next_cursor: number | null;
};

export type MemoryNoteVersion = {
  id: string;
  note_id: string;
  version_no: number;
  kind: MemoryNoteKind;
  title: string;
  body: string;
  tags: string[];
  occurred_at: string;
  created_at: string;
};
