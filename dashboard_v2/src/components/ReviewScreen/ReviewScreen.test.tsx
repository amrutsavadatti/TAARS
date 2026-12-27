// The server is a stand-in, and every document and person is made up.
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { DocumentsScreen } from "../DocumentsScreen/DocumentsScreen";

const summary = {
  id: "d1",
  filename: "made-up-resume.pdf",
  size_bytes: 10,
  version: 1,
  replaces_id: null,
  status: "done",
  error: null,
  created_at: "2026-01-01T00:00:00Z",
  approved_at: null as string | null,
};
const chunk = { id: "c1", page: 1, excluded: false, context: "Resume", content: "Built a made-up thing.", flags: ["phone number"] };
const fact = {
  id: "f1",
  page: 1,
  excluded: false,
  kind: "role",
  title: "Engineer",
  organization: "Madeup Ltd",
  start_date: "2020-01",
  end_date: "2021-01",
  is_current: false,
  skills: ["Python"],
  summary: null,
  source_text: "Engineer",
};

function reviewServer(options: { refuse?: string; approved?: boolean } = {}) {
  let detail = {
    ...summary,
    approved_at: options.approved ? "2026-01-02T00:00:00Z" : null,
    removed: [{ category: "pay", place: "Private" }],
    chunks: [chunk],
    facts: [fact],
    links: [],
  };
  const sent: [string, string, unknown][] = [];
  const reply = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });

  vi.stubGlobal("fetch", async (url: string, init: RequestInit) => {
    const body = typeof init.body === "string" ? JSON.parse(init.body) : init.body;
    if (init.method !== "GET") sent.push([init.method!, url, body]);
    if (url.endsWith("/approve")) {
      detail = { ...detail, approved_at: "2026-01-02T00:00:00Z" };
      return reply(detail);
    }
    if (url.endsWith("/versions")) return reply({ ...summary, id: "d2", duplicate: false }, 201);
    if (init.method === "PATCH") {
      if (options.refuse) {
        return reply({ detail: [{ msg: `Value error, ${options.refuse}` }] }, 422);
      }
      return reply({ ...(url.includes("/facts/") ? detail.facts[0] : detail.chunks[0]), ...body });
    }
    if (url.startsWith("/api/v1/similar")) return reply([]);
    if (url === "/api/v1/documents") return reply([detail]);
    return reply(detail);
  });
  return sent;
}

async function openReview() {
  render(<DocumentsScreen />);
  await userEvent.click(await screen.findByRole("button", { name: "Review made-up-resume.pdf" }));
  await screen.findByRole("heading", { name: "made-up-resume.pdf" });
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("a correction is sent with only what changed, and then approved", async () => {
  const sent = reviewServer();
  const user = userEvent.setup();
  await openReview();

  await user.click(screen.getByRole("button", { name: "Edit Engineer" }));
  await user.clear(screen.getByLabelText("Title"));
  await user.type(screen.getByLabelText("Title"), "Senior Engineer");
  await user.clear(screen.getByLabelText("Organization"));
  await user.click(screen.getByRole("button", { name: "Save correction" }));
  expect(await screen.findByText("Senior Engineer")).toBeTruthy();
  await user.click(screen.getByRole("button", { name: "Approve" }));

  expect((await screen.findByRole("status")).textContent).toContain("Approved");
  expect(sent).toEqual([
    ["PATCH", "/api/v1/documents/d1/facts/f1", { title: "Senior Engineer", organization: null }],
    ["POST", "/api/v1/documents/d1/approve", undefined],
  ]);
});

test("what was removed and what to check are pointed out", async () => {
  reviewServer();
  await openReview();

  expect(screen.getByText("Private details were removed (1)")).toBeTruthy();
  expect(screen.getByText("pay under “Private”")).toBeTruthy();
  expect(screen.getByText(/Contains a phone number/)).toBeTruthy();
});

test("an item can be left out", async () => {
  const sent = reviewServer();
  await openReview();

  await userEvent.click(screen.getByRole("button", { name: "Text sections (1)" }));
  await userEvent.click(screen.getByLabelText("Use section 1"));

  expect((screen.getByLabelText("Use section 1") as HTMLInputElement).checked).toBe(false);
  expect(sent).toEqual([["PATCH", "/api/v1/documents/d1/chunks/c1", { excluded: true }]]);
});

test("a refused correction says why and keeps the form open", async () => {
  reviewServer({ refuse: "That can't be saved." });
  const user = userEvent.setup();
  await openReview();

  await user.click(screen.getByRole("button", { name: "Text sections (1)" }));
  await user.click(screen.getByRole("button", { name: "Edit section 1" }));
  await user.type(screen.getByLabelText("Text"), " More.");
  await user.click(screen.getByRole("button", { name: "Save correction" }));

  expect((await screen.findByRole("alert")).textContent).toBe("That can't be saved.");
  expect((screen.getByLabelText("Text") as HTMLTextAreaElement).value).toContain("More.");
});

test("a badly written date isn't sent", async () => {
  const sent = reviewServer();
  const user = userEvent.setup();
  await openReview();

  await user.click(screen.getByRole("button", { name: "Edit Engineer" }));
  await user.clear(screen.getByLabelText("Start (YYYY-MM)"));
  await user.type(screen.getByLabelText("Start (YYYY-MM)"), "Jan 2020");
  await user.click(screen.getByRole("button", { name: "Save correction" }));

  expect(screen.getByRole("alert").textContent).toContain("YYYY");
  expect(sent).toHaveLength(0);
});

test("a new version of an approved document goes to its own address", async () => {
  const sent = reviewServer({ approved: true });
  render(<DocumentsScreen />);

  const input = await screen.findByLabelText("New version of made-up-resume.pdf");
  await userEvent.upload(input, new File(["new"], "resume.pdf", { type: "application/pdf" }));

  expect(sent).toHaveLength(1);
  expect(sent[0][1]).toBe("/api/v1/documents/d1/versions");
});
