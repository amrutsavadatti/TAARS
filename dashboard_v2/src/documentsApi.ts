import { request } from "./api";

export interface Document {
  id: string;
  filename: string;
  size_bytes: number;
  version: number;
  status: "queued" | "running" | "done" | "failed";
  error: string | null;
  created_at: string;
  approved_at: string | null;
}

export const listDocuments = () => request<Document[]>("GET", "/documents");

export function uploadDocument(file: File) {
  const form = new FormData();
  form.append("file", file);
  return request<Document & { duplicate: boolean }>("POST", "/documents", form);
}

export const deleteDocument = (id: string) => request<void>("DELETE", `/documents/${id}`);
