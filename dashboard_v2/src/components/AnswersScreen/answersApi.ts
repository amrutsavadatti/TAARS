import { request } from "../../api/client";

export interface Answer {
  id: string;
  question: string;
  answer: string;
  active: boolean;
}

export interface Gap {
  id: string;
  question: string;
  times_asked: number;
}

export const listAnswers = () => request<Answer[]>("GET", "/answers");
export const listGaps = () => request<Gap[]>("GET", "/gaps");
/** With `gapId`, that unanswered question leaves the list. */
export const addAnswer = (question: string, answer: string, gapId?: string) =>
  request<Answer>("POST", "/answers", { question, answer, gap_id: gapId });
export const changeAnswer = (id: string, change: Partial<Omit<Answer, "id">>) =>
  request<Answer>("PATCH", `/answers/${id}`, change);
export const deleteAnswer = (id: string) => request<void>("DELETE", `/answers/${id}`);
export const dismissGap = (id: string) => request<void>("DELETE", `/gaps/${id}`);
