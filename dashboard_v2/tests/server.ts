// A stand-in for fetch, shared by the tests.
import { vi } from "vitest";

export type Reply = [status: number, body?: unknown];

/** Answers each "METHOD path" in turn with the replies listed for it. */
export function server(replies: Record<string, Reply[]>) {
  const fake = vi.fn(async (url: string, init: RequestInit) => {
    const key = `${init.method} ${url}`;
    const next = replies[key]?.shift();
    if (!next) throw new Error(`No reply for ${key}`);
    const [status, body] = next;
    return new Response(body === undefined ? null : JSON.stringify(body), { status });
  });
  vi.stubGlobal("fetch", fake);
  return fake;
}

export const emptyProfile = (): Record<string, Reply[]> => ({
  "GET /api/v1/profile": [[200, { fields: [] }]],
  "GET /api/v1/settings": [[200, { answer_logistics: false }]],
});
