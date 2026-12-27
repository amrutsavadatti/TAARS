// The server is a stand-in, and every file and person is made up.
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import type { Document } from "../../api/documents";
import { DocumentsScreen } from "./DocumentsScreen";

const doc = (status: Document["status"], extra: Partial<Document> = {}): Document => ({
  id: "d1",
  filename: "made-up-resume.pdf",
  size_bytes: 10,
  version: 1,
  replaces_id: null,
  status,
  error: null,
  created_at: "2026-01-01T00:00:00Z",
  approved_at: null,
  ...extra,
});

/** `lists` are what each look at the list returns in turn; the last one repeats. */
function documentServer(lists: Document[][], upload?: [number, unknown]) {
  const fake = vi.fn(async (_url: string, init: RequestInit) => {
    if (init.method === "POST") return new Response(JSON.stringify(upload![1]), { status: upload![0] });
    if (init.method === "DELETE") return new Response(null, { status: 204 });
    if (_url.includes("/similar")) return new Response("[]");
    const list = lists.length > 1 ? lists.shift() : lists[0];
    return new Response(JSON.stringify(list));
  });
  vi.stubGlobal("fetch", fake);
  return fake;
}

const pdf = () => new File(["made up"], "made-up-resume.pdf", { type: "application/pdf" });
const chooser = () => screen.getByLabelText(/Upload a PDF or Word file/);

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("an upload waits for Process, then shows its progress until ready", async () => {
  const fake = documentServer(
    [[], [doc("queued")], [doc("queued")], [doc("running")], [doc("done")]],
    [201, { ...doc("queued"), duplicate: false }],
  );
  render(<DocumentsScreen pollMs={20} />);
  await screen.findByText("Nothing uploaded yet.");

  await userEvent.upload(chooser(), pdf());

  expect(await screen.findByText("Uploaded. Press Process to read it.")).toBeTruthy();
  // A file that is only waiting isn't asked about, so the server can rest.
  const uploaded = fake.mock.calls.length;
  await new Promise((done) => setTimeout(done, 80));
  expect(fake.mock.calls.length).toBe(uploaded);

  await userEvent.click(screen.getByRole("button", { name: "Process uploads" }));

  expect(await screen.findByText("Waiting to start…")).toBeTruthy();
  expect(await screen.findByText("Reading and indexing…")).toBeTruthy();
  expect(await screen.findByText("Ready to review")).toBeTruthy();
  const [, sent] = fake.mock.calls.find(([, init]) => init.method === "POST")!;
  expect(sent.body).toBeInstanceOf(FormData);
  expect(sent.headers).not.toHaveProperty("Content-Type");
  // Nothing is left to wait for, so it stops asking.
  const asked = fake.mock.calls.length;
  await new Promise((done) => setTimeout(done, 80));
  expect(fake.mock.calls.length).toBe(asked);
});

test("a failed document says why", async () => {
  documentServer([[doc("failed", { error: "The PDF has no text." })]]);

  render(<DocumentsScreen />);

  expect(await screen.findByText("Failed: The PDF has no text.")).toBeTruthy();
});

test("another kind of file isn't sent", async () => {
  const fake = documentServer([[]]);
  render(<DocumentsScreen />);
  await screen.findByText("Nothing uploaded yet.");

  await userEvent.upload(chooser(), new File(["x"], "notes.txt"), { applyAccept: false });

  expect(screen.getByRole("alert").textContent).toContain("PDF or Word");
  expect(fake.mock.calls.every(([, init]) => init.method === "GET")).toBe(true);
});

test("a refused upload says why", async () => {
  documentServer([[]], [413, { detail: "The file is larger than 10 MB." }]);
  render(<DocumentsScreen />);
  await screen.findByText("Nothing uploaded yet.");

  await userEvent.upload(chooser(), pdf());

  expect((await screen.findByRole("alert")).textContent).toContain("larger than 10 MB");
});

test("deleting asks first, then removes the document", async () => {
  const fake = documentServer([[doc("done")], []]);
  const user = userEvent.setup();
  render(<DocumentsScreen />);
  const deleted = () => fake.mock.calls.filter(([, init]) => init.method === "DELETE");

  await user.click(await screen.findByRole("button", { name: "Delete made-up-resume.pdf" }));
  await user.click(screen.getByRole("button", { name: "Keep" }));
  expect(deleted()).toHaveLength(0);
  await user.click(screen.getByRole("button", { name: "Delete made-up-resume.pdf" }));
  await user.click(screen.getByRole("button", { name: "Yes, delete" }));

  expect(await screen.findByText("Nothing uploaded yet.")).toBeTruthy();
  expect(deleted()[0][0]).toBe("/api/v1/documents/d1");
});
