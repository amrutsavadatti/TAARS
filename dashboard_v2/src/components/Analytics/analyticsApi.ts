import { request } from "../../api/client";

export interface Analytics {
  /** Each of the last 30 days, oldest first. */
  days: { date: string; questions: number }[];
  chats: number;
  questions: number;
  answered: number;
  partly: number;
  unanswered: number;
  asked_about: { kind: string; name: string; count: number }[];
  top_questions: { question: string; count: number }[];
}

export const analyticsPath = () =>
  `/analytics?tz=${encodeURIComponent(Intl.DateTimeFormat().resolvedOptions().timeZone)}`;

export const getAnalytics = () => request<Analytics>("GET", analyticsPath());
