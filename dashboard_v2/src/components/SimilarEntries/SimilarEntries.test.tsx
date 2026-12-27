// The server is a stand-in, and every job and file is made up.
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { SimilarEntries } from "./SimilarEntries";
import type { LeftOver, SimilarEntry, SimilarGroup } from "../../api/similar";
import { server } from "../../test/server";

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
const TEXTS = "GET /api/v1/similar/sections";
const none = (times: number) => Array.from({ length: times }, () => [200, []] as [number, unknown]);
const patch = (n: number) => `PATCH /api/v1/documents/d${n}/facts/f${n}`;
const sent = (fake: ReturnType<typeof server>) =>
  fake.mock.calls
    .filter(([, init]) => init.method !== "GET")
    .map(([url, init]) => [url, JSON.parse(init.body as string)]);

const settle = async () =>
  userEvent.click(await screen.findByRole("button", { name: "Settle them" }));

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("keeping one leaves the others out, and can be undone", async () => {
  const fake = server({
    [LIST]: [[200, [GROUP]], [200, []], [200, [GROUP]]],
    [TEXTS]: none(3),
    [patch(1)]: [[200, {}], [200, {}]],
    [patch(3)]: [[200, {}], [200, {}]],
  });
  const user = userEvent.setup();
  render(<SimilarEntries refreshKey="" />);
  await settle();
  expect(await screen.findByText("2024-07")).toHaveProperty("tagName", "MARK");
  expect(screen.getByText(/https:\/\/example.com\/w/)).toBeTruthy();

  await user.click(screen.getByRole("button", { name: "Keep only Web Developer from made-up-2.pdf" }));
  await user.click(await screen.findByRole("button", { name: "Undo" }));

  expect(await screen.findByText("1 of 1")).toBeTruthy();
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
    [TEXTS]: none(3),
    [patch(3)]: [[200, {}]],
    "POST /api/v1/similar/keep-both": [[204]],
  });
  const user = userEvent.setup();
  render(<SimilarEntries refreshKey="" />);
  await settle();

  await user.click(await screen.findByLabelText("Use Web Developer from made-up-3.pdf"));
  await user.click(await screen.findByRole("button", { name: "Keep separate" }));

  expect(sent(fake).at(-1)).toEqual(["/api/v1/similar/keep-both", { fact_ids: ["f1", "f2"] }]);
});

test("a review shows only the groups its document is part of", async () => {
  server({ [LIST]: [[200, [GROUP]]], [TEXTS]: none(1) });

  const { container } = render(<SimilarEntries refreshKey="" documentId="elsewhere" />);
  await new Promise((done) => setTimeout(done, 20));

  expect(container.textContent).toBe("");
});

const wording = (n: number, end: string) => ({
  document_id: `d${n}`,
  filename: `made-up-${n}.pdf`,
  title: "Web Developer",
  organization: "Acme",
  start_date: "2021-08",
  end_date: end,
  is_current: false,
});
const LEFT: LeftOver = {
  fact_id: "f2",
  approved: true,
  left_out: wording(2, "2024-07"),
  kept: [wording(1, "2024-05")],
  sections: [
    {
      id: "c1",
      document_id: "d2",
      context: "Resume",
      content: "At Acme until July 2024.",
      page: 1,
      excluded: false,
      also: ["Barista"],
    },
  ],
};

test("the text around a left-out entry can be corrected and then passed", async () => {
  const fake = server({
    [LIST]: none(3),
    [TEXTS]: [[200, [LEFT]], [200, [LEFT]], [200, []]],
    "PATCH /api/v1/documents/d2/chunks/c1": [[200, {}]],
    "POST /api/v1/similar/sections/checked": [[204]],
  });
  const user = userEvent.setup();
  render(<SimilarEntries refreshKey="" />);
  await settle();
  expect(await screen.findByText("At Acme until July 2024.")).toBeTruthy();
  expect(screen.getByText(/also leaves out: Barista/)).toBeTruthy();
  expect(screen.getByText(/Now:/).parentElement!.textContent).toContain("2024-05");

  await user.click(screen.getByRole("button", { name: "Edit section 1 of Web Developer" }));
  await user.clear(screen.getByLabelText("Text"));
  await user.type(screen.getByLabelText("Text"), "At Acme until May 2024.");
  await user.click(screen.getByRole("button", { name: "Save correction" }));
  await user.click(await screen.findByRole("button", { name: /is fine/ }));

  expect(sent(fake)).toEqual([
    ["/api/v1/documents/d2/chunks/c1", { content: "At Acme until May 2024." }],
    ["/api/v1/similar/sections/checked", { fact_id: "f2" }],
  ]);
  expect(screen.queryByText(/Text to check/)).toBeNull();
});

test("sent here to settle, it opens without another click", async () => {
  server({ [LIST]: [[200, [GROUP]]], [TEXTS]: none(1) });
  const opened = vi.fn();

  render(<SimilarEntries refreshKey="" openNow onOpened={opened} />);

  expect(await screen.findByText("1 of 1")).toBeTruthy();
  expect(opened).toHaveBeenCalled();
});

test("entries are combined with editable text, unticked ones left alone, and undone", async () => {
  const group: SimilarGroup = {
    ...GROUP,
    entries: [
      entry(1, { summary: "Built ads.", skills: ["Kafka"] }),
      entry(2, { end_date: "2024-07", summary: "Built search.", skills: ["kafka", "Go"] }),
      entry(3, { title: "Associate Web Developer" }),
    ],
  };
  const fake = server({
    [LIST]: [[200, [group]], [200, []], [200, [group]]],
    [TEXTS]: none(3),
    "POST /api/v1/similar/combine": [[201, { fact_id: "f1" }]],
    "POST /api/v1/similar/f1/separate": [[204]],
  });
  const user = userEvent.setup();
  render(<SimilarEntries refreshKey="" />);
  await settle();

  await user.click(await screen.findByLabelText("Combine Associate Web Developer from made-up-3.pdf"));
  await user.click(screen.getByRole("button", { name: "Combine 2 entries" }));
  const description = screen.getByLabelText(/Description/) as HTMLTextAreaElement;
  expect(description.value).toBe("Built ads.\nBuilt search.");
  await user.type(description, " Both at scale.");
  await user.click(screen.getByRole("button", { name: "Use End 2024-07" }));
  await user.click(screen.getByRole("button", { name: "Save combined entry" }));

  const body = JSON.parse(fake.mock.calls.find(([url]) => url.endsWith("/combine"))![1].body as string);
  expect(body).toMatchObject({
    fact_ids: ["f1", "f2"],
    end_date: "2024-07",
    skills: ["kafka", "Go"],
    summary: "Built ads.\nBuilt search. Both at scale.",
  });
  await user.click(await screen.findByRole("button", { name: "Undo" }));
  expect(await screen.findByText("1 of 1")).toBeTruthy();
});
