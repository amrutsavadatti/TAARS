// The server is a stand-in that stores what is saved. Every person is made up.
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import type { Field } from "../src/profileApi";
import { ProfileScreen } from "../src/ProfileScreen";

const field = (key: string, label: string, extra: Partial<Field> = {}): Field => ({
  key,
  label,
  group: "About",
  kind: "line",
  max_length: 200,
  logistics: false,
  value: "",
  share: false,
  ...extra,
});

function storingServer(fail: { save?: string; load?: boolean } = {}) {
  let fields = [
    field("headline", "Headline"),
    field("notice_period", "Notice period", { group: "Logistics", logistics: true }),
  ];
  let settings = { answer_logistics: false };
  const sent: unknown[] = [];
  const reply = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });

  vi.stubGlobal("fetch", async (url: string, init: RequestInit) => {
    if (fail.load) return reply({}, 500);
    const body = init.body ? JSON.parse(init.body as string) : undefined;
    if (body) sent.push(body);
    if (url === "/api/v1/settings") {
      if (body) settings = body;
      return reply(settings);
    }
    if (body) {
      if (fail.save) return reply({ detail: fail.save }, 422);
      fields = fields.map((f) => ({ ...f, ...body.fields[f.key] }));
    }
    return reply({ fields });
  });
  return sent;
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("saved answers and switches are still there after a reload", async () => {
  const sent = storingServer();
  const user = userEvent.setup();
  render(<ProfileScreen />);

  await user.type(await screen.findByLabelText("Headline"), "Made-up engineer");
  expect(screen.queryByLabelText("Notice period")).toBeNull(); // one step at a time
  await user.click(screen.getByRole("button", { name: "Save and next" }));
  await user.type(await screen.findByLabelText("Notice period"), "Two weeks");
  await user.click(screen.getByLabelText("Share Notice period")); // kept private
  await user.click(screen.getByLabelText(/Answer questions about salary/));
  await user.click(screen.getByRole("button", { name: "Save" }));
  expect((await screen.findByRole("status")).textContent).toBe("Saved.");

  cleanup();
  render(<ProfileScreen />);

  const headline = (await screen.findByLabelText("Headline")) as HTMLInputElement;
  expect(headline.value).toBe("Made-up engineer");
  expect((screen.getByLabelText("Share Headline") as HTMLInputElement).checked).toBe(true);
  await user.click(screen.getByRole("button", { name: "Logistics" }));
  expect((screen.getByLabelText("Share Notice period") as HTMLInputElement).checked).toBe(false);
  expect((screen.getByLabelText(/salary/) as HTMLInputElement).checked).toBe(true);
  expect(sent).toContainEqual({ answer_logistics: true });
});

test("a shared logistics field says when it still won't be told", async () => {
  storingServer();
  const user = userEvent.setup();
  render(<ProfileScreen />);

  await user.click(await screen.findByRole("button", { name: "Logistics" }));
  await user.type(screen.getByLabelText("Notice period"), "Two weeks");
  expect(screen.getByText(/not told until/)).toBeTruthy();
  await user.click(screen.getByLabelText(/Answer questions about salary/));

  expect(screen.queryByText(/not told until/)).toBeNull();
});

test("a refused save shows why and keeps what was typed", async () => {
  storingServer({ save: "Headline must be a single line of text." });
  const user = userEvent.setup();
  render(<ProfileScreen />);

  await user.type(await screen.findByLabelText("Headline"), "Made-up engineer");
  await user.click(screen.getByRole("button", { name: "Save and next" }));

  expect((await screen.findByRole("alert")).textContent).toContain("single line");
  expect((screen.getByLabelText("Headline") as HTMLInputElement).value).toBe("Made-up engineer");
});

test("no form is offered if the saved answers couldn't be loaded", async () => {
  storingServer({ load: true });

  render(<ProfileScreen />);

  expect(await screen.findByRole("alert")).toBeTruthy();
  expect(screen.queryByRole("button", { name: /Save|Next/ })).toBeNull();
});

test("filling a field in shares it, until the owner switches it off", async () => {
  storingServer();
  const user = userEvent.setup();
  render(<ProfileScreen />);
  const box = () => screen.getByLabelText("Headline");
  const shared = () => (screen.getByLabelText("Share Headline") as HTMLInputElement).checked;
  await screen.findByLabelText("Headline");
  expect(shared()).toBe(false);

  await user.type(box(), "Made-up");
  expect(shared()).toBe(true);
  await user.click(screen.getByLabelText("Share Headline"));
  await user.type(box(), " engineer");
  expect(shared()).toBe(false);
  await user.click(screen.getByRole("button", { name: "Save and next" }));
  await screen.findByRole("status");
  await user.click(screen.getByRole("button", { name: "Back" }));
  await user.type(box(), "!");
  expect(shared()).toBe(false);
  await user.clear(box());
  expect(shared()).toBe(false);
});
