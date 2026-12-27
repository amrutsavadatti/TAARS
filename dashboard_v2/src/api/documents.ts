import { request } from "./client";

export interface Document {
  id: string;
  filename: string;
  size_bytes: number;
  version: number;
  /** Set while a new version waits for approval. */
  replaces_id: string | null;
  status: "queued" | "running" | "done" | "failed";
  error: string | null;
  created_at: string;
  approved_at: string | null;
}

export const listDocuments = () => request<Document[]>("GET", "/documents");

/** Starts reading whatever is waiting. Uploads stay queued until then. */
export const processDocuments = () => request<unknown>("POST", "/documents/process");

/** With `replaces`, the file is a new version of that document. */
export function uploadDocument(file: File, replaces?: string) {
  const form = new FormData();
  form.append("file", file);
  const path = replaces ? `/documents/${replaces}/versions` : "/documents";
  return request<Document & { duplicate: boolean }>("POST", path, form);
}

export const deleteDocument = (id: string) => request<void>("DELETE", `/documents/${id}`);

interface Extracted {
  id: string;
  page: number | null;
  excluded: boolean;
}
export interface Chunk extends Extracted {
  context: string;
  content: string;
  /** Details the owner may not want shared, such as a phone number. */
  flags: string[];
}
export interface Fact extends Extracted {
  kind: string;
  title: string;
  organization: string | null;
  start_date: string | null;
  end_date: string | null;
  is_current: boolean;
  skills: string[];
  summary: string | null;
  source_text: string;
}
export interface Link extends Extracted {
  url: string;
  text: string;
}
export interface Detail extends Document {
  /** What was taken out for privacy. The text itself isn't kept. */
  removed: { category: string; place: string }[];
  chunks: Chunk[];
  facts: Fact[];
  links: Link[];
}
export type Kind = "chunks" | "facts" | "links";

export const getDocument = (id: string) => request<Detail>("GET", `/documents/${id}`);
export const approveDocument = (id: string) => request<Detail>("POST", `/documents/${id}/approve`);
export const changeItem = <T>(id: string, kind: Kind, itemId: string, change: object) =>
  request<T>("PATCH", `/documents/${id}/${kind}/${itemId}`, change);
