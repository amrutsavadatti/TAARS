import { request } from "../../api/client";

export interface Field {
  key: string;
  group: string;
  label: string;
  kind: "line" | "text" | "email" | "link";
  max_length: number;
  logistics: boolean;
  value: string;
  share: boolean;
}

export interface Profile {
  fields: Field[];
  /** The opt-in that shared logistics fields also need. */
  answerLogistics: boolean;
}

interface Settings {
  answer_logistics: boolean;
}

export async function loadProfile(): Promise<Profile> {
  const [profile, settings] = await Promise.all([
    request<{ fields: Field[] }>("GET", "/profile"),
    request<Settings>("GET", "/settings"),
  ]);
  return { fields: profile.fields, answerLogistics: settings.answer_logistics };
}

/** Returns what was stored, since the server tidies values such as web addresses. */
export async function saveProfile({ fields, answerLogistics }: Profile): Promise<Profile> {
  const saved = await request<{ fields: Field[] }>("PUT", "/profile", {
    fields: Object.fromEntries(fields.map((f) => [f.key, { value: f.value, share: f.share }])),
  });
  const settings = await request<Settings>("PUT", "/settings", {
    answer_logistics: answerLogistics,
  });
  return { fields: saved.fields, answerLogistics: settings.answer_logistics };
}
