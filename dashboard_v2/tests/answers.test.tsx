// The server is a stand-in, and every question and person is made up.
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { AnswersScreen } from "../src/AnswersScreen";

function answerServer() {
  let answers = [{ id: "a1", question: "Favourite editor?", answer: "Vim.", active: true }];
  let gaps = [{ id: "g1", question: "Do they know Rust? <img src=x>", times_asked: 3 }];
  const sent: [string, string, unknown][] = [];
  const reply = (body: unknown, status = 200) =>
    new Response(status === 204 ? null : JSON.stringify(body), { status });

  vi.stubGlobal("fetch", async (url: string, init: RequestInit) => {
    const method = init.method!;
    const body = init.body ? JSON.parse(init.body as string) : undefined;
    if (method !== "GET") sent.push([method, url, body]);
    const id = url.split("/").pop();
    if (url.includes("/gaps")) {
      if (method === "DELETE") gaps = gaps.filter((g) => g.id !== id);
      return reply(gaps, method === "DELETE" ? 204 : 200);
    }
    if (method === "POST") {
      gaps = gaps.filter((g) => g.id !== body.gap_id);
      answers = [{ id: "a2", active: true, question: body.question, answer: body.answer }, ...answers];
    }
    if (method === "PATCH") answers = answers.map((a) => (a.id === id ? { ...a, ...body } : a));
    if (method === "DELETE") answers = answers.filter((a) => a.id !== id);
    return reply(answers, method === "DELETE" ? 204 : 200);
  });
  return sent;
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("answering an unanswered question saves it and takes it off the list", async () => {
  const sent = answerServer();
  const user = userEvent.setup();
  const { container } = render(<AnswersScreen />);

  await user.click(await screen.findByRole("button", { name: /^Answer: Do they know Rust/ }));
  await user.type(screen.getByLabelText("Answer"), "A made-up yes.");
  await user.click(screen.getByRole("button", { name: "Save answer" }));

  expect(await screen.findByText("Unanswered questions (0)")).toBeTruthy();
  expect(screen.getByText("Saved answers (2)")).toBeTruthy();
  expect(sent).toEqual([
    ["POST", "/api/v1/answers", { question: "Do they know Rust? <img src=x>", answer: "A made-up yes.", gap_id: "g1" }],
  ]);
  expect(container.querySelector("img")).toBeNull();
});

test("an unanswered question can be dismissed", async () => {
  const sent = answerServer();
  render(<AnswersScreen />);

  await userEvent.click(await screen.findByRole("button", { name: /^Dismiss/ }));

  expect(await screen.findByText("Unanswered questions (0)")).toBeTruthy();
  expect(sent).toEqual([["DELETE", "/api/v1/gaps/g1", undefined]]);
});

test("a saved answer can be edited, switched off and deleted", async () => {
  const sent = answerServer();
  const user = userEvent.setup();
  render(<AnswersScreen />);

  await user.click(await screen.findByRole("button", { name: "Saved answers (1)" }));
  await user.click(screen.getByRole("button", { name: "Edit: Favourite editor?" }));
  await user.clear(screen.getByLabelText("Answer"));
  await user.type(screen.getByLabelText("Answer"), "Emacs.");
  await user.click(screen.getByRole("button", { name: "Save change" }));
  await user.click(await screen.findByLabelText("Use: Favourite editor?"));
  await user.click(screen.getByRole("button", { name: "Delete: Favourite editor?" }));
  await user.click(screen.getByRole("button", { name: "Yes, delete" }));

  expect(await screen.findByText("Saved answers (0)")).toBeTruthy();
  expect(sent.map(([method, , body]) => [method, body])).toEqual([
    ["PATCH", { question: "Favourite editor?", answer: "Emacs." }],
    ["PATCH", { active: false }],
    ["DELETE", undefined],
  ]);
});

test("an empty answer isn't sent", async () => {
  const sent = answerServer();
  render(<AnswersScreen />);
  await screen.findByText("Saved answers (1)");

  await userEvent.click(screen.getByRole("button", { name: "New answer" }));
  await userEvent.click(screen.getByRole("button", { name: "Save answer" }));

  expect(screen.getByRole("alert")).toBeTruthy();
  expect(sent).toHaveLength(0);
});
