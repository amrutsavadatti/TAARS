import { request } from "./client";
import type { Chunk, Fact } from "./documents";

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

export interface Wording {
  document_id: string;
  filename: string;
  title: string;
  organization: string | null;
  start_date: string | null;
  end_date: string | null;
  is_current: boolean;
}

/** A left-out entry whose document still has text that may say the same. */
export interface LeftOver {
  fact_id: string;
  approved: boolean;
  left_out: Wording;
  /** The entries still in use about the same thing, to compare against. */
  kept: Wording[];
  sections: (Omit<Chunk, "flags"> & { document_id: string; also: string[] })[];
}

export const getLeftOvers = () => request<LeftOver[]>("GET", "/similar/sections");
export const markChecked = (factId: string) =>
  request<void>("POST", "/similar/sections/checked", { fact_id: factId });

/** The entries, and what the one they become should say. */
export interface Combination {
  fact_ids: string[];
  title: string;
  organization: string | null;
  start_date: string | null;
  end_date: string | null;
  is_current: boolean;
  skills: string[];
  summary: string | null;
}

export const combine = (body: Combination) =>
  request<{ fact_id: string }>("POST", "/similar/combine", body);
export const separate = (factId: string) => request<void>("POST", `/similar/${factId}/separate`);
