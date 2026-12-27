// The server is a stand-in, and every job and file is made up.
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { SimilarEntries } from "../src/SimilarEntries";
import type { SimilarEntry, SimilarGroup } from "../src/similarApi";
import { server } from "./server";

const entry = (n: number, extra: Partial<SimilarEntry> = {}): SimilarEntry => ({
  id: `f${n}`,
  document_id: `d${n}`,
  filename: `made-up-${n}.pdf`,
  approved: true,
  links: [],
  page: 1,
  excluded: false,
  kind: "role",
  title: "Web Developer",
  organization: "Acme",
  start_date: "2021-08",
  end_date: "2024-05",
  is_current: false,
  skills: [],
  summary: null,
  source_text: "",
  ...extra,
});

const GROUP: SimilarGroup = {
  kind: "role",
  differs: ["end_date"],
  entries: [entry(1), entry(2, { end_date: "2024-07", links: ["https://example.com/w"] }), entry(3)],
};
const LIST = "GET /api/v1/similar";
const patch = (n: number) => `PATCH /api/v1/documents/d${n}/facts/f${n}`;
const sent = (fake: ReturnType<typeof server>) =>
  fake.mock.calls
    .filter(([, init]) => init.method !== "GET")
    .map(([url, init]) => [url, JSON.parse(init.body as string)]);

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("keeping one leaves the others out, and can be undone", async () => {
  const fake = server({
    [LIST]: [[200, [GROUP]], [200, []], [200, [GROUP]]],
    [patch(1)]: [[200, {}], [200, {}]],
    [patch(3)]: [[200, {}], [200, {}]],
  });
  const user = userEvent.setup();
  render(<SimilarEntries refreshKey="" />);
  expect(await screen.findByText("2024-07")).toHaveProperty("tagName", "MARK");
  expect(screen.getByText(/https:\/\/example.com\/w/)).toBeTruthy();

  await user.click(screen.getByRole("button", { name: "Keep only Web Developer from made-up-2.pdf" }));
  await user.click(await screen.findByRole("button", { name: "Undo" }));

  expect(await screen.findByText("Similar entries (1)")).toBeTruthy();
  expect(sent(fake).map(([url, body]) => [url.slice(-2), body.excluded])).toEqual([
    ["f1", true],
    ["f3", true],
    ["f1", false],
    ["f3", false],
  ]);
});

test("one entry can be removed, or all kept as different things", async () => {
  const two = { ...GROUP, entries: GROUP.entries.slice(0, 2) };
  const fake = server({
    [LIST]: [[200, [GROUP]], [200, [two]], [200, []]],
    [patch(3)]: [[200, {}]],
    "POST /api/v1/similar/keep-both": [[204]],
  });
  const user = userEvent.setup();
  render(<SimilarEntries refreshKey="" />);

  await user.click(await screen.findByLabelText("Use Web Developer from made-up-3.pdf"));
  await user.click(await screen.findByRole("button", { name: /Keep both/ }));

  expect(sent(fake).at(-1)).toEqual(["/api/v1/similar/keep-both", { fact_ids: ["f1", "f2"] }]);
});

test("a review shows only the groups its document is part of", async () => {
  server({ [LIST]: [[200, [GROUP]]] });

  const { container } = render(<SimilarEntries refreshKey="" documentId="elsewhere" />);
  await new Promise((done) => setTimeout(done, 20));

  expect(container.textContent).toBe("");
});
