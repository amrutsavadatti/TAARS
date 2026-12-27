import { request } from "./api";
import type { Fact } from "./documentsApi";

export interface SimilarEntry extends Fact {
  document_id: string;
  filename: string;
  approved: boolean;
  links: string[];
}

export interface SimilarGroup {
  kind: string;
  /** Which of title, organization, start_date and end_date aren't all the same. */
  differs: string[];
  entries: SimilarEntry[];
}

export const getSimilar = () => request<SimilarGroup[]>("GET", "/similar");
export const keepAll = (ids: string[]) =>
  request<void>("POST", "/similar/keep-both", { fact_ids: ids });
