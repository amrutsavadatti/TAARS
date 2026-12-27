import type { FieldSpec } from "./EditableItem";

export const FACT_FIELDS: FieldSpec[] = [
  { name: "title", label: "Title" },
  { name: "organization", label: "Organization", clearable: true },
  { name: "start_date", label: "Start (YYYY-MM)", type: "date", clearable: true },
  { name: "end_date", label: "End (YYYY-MM)", type: "date", clearable: true },
  { name: "is_current", label: "Still ongoing", type: "checkbox" },
  { name: "skills", label: "Skills, separated by commas", type: "list" },
  { name: "summary", label: "Summary", type: "textarea", clearable: true },
];

export const CHUNK_FIELDS: FieldSpec[] = [{ name: "content", label: "Text", type: "textarea" }];
