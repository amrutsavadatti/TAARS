// The server is a stand-in, and every file, question and person is made up.
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { emptyDashboard, server } from "../../test/server";
import { App } from "../App/App";
import { HomeScreen } from "./HomeScreen";

const waiting = {
  id: "d1",
  filename: "made-up-resume.pdf",
  size_bytes: 10,
  version: 1,
  replaces_id: null,
  status: "done",
  error: null,
  created_at: "2026-01-01T00:00:00Z",
  approved_at: null,
};
const gap = { id: "g1", question: "Do they know Rust?", times_asked: 1 };

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("what is waiting is listed, and each button says where to go", async () => {
  server({
    ...emptyDashboard(),
    "GET /api/v1/documents": [[200, [waiting]]],
    "GET /api/v1/gaps": [[200, [gap]]],
  });
  const onGo = vi.fn();
  render(<HomeScreen name="Maya Example" active onGo={onGo} />);

  await userEvent.click(await screen.findByRole("button", { name: /^Review: made-up-resume/ }));
  await userEvent.click(screen.getByRole("button", { name: /^Answer: 1 question / }));
  await userEvent.click(screen.getByRole("button", { name: /^Fill in/ }));

  expect(onGo.mock.calls.map(([to]) => to)).toEqual([
    { to: "review", id: "d1" },
    { to: "answers" },
    { to: "profile" },
  ]);
});

test("Review opens that file", async () => {
  const detail = { ...waiting, removed: [], chunks: [], facts: [], links: [] };
  server({
    ...emptyDashboard(),
    "GET /api/v1/me": [[200, { name: "Maya Example", email: "maya@example.com" }]],
    "GET /api/v1/documents": [[200, [waiting]], [200, [waiting]]],
    "GET /api/v1/documents/d1": [[200, detail]],
    "GET /api/v1/similar": [[200, []], [200, []], [200, []]],
    "GET /api/v1/similar/sections": [[200, []], [200, []], [200, []]],
  });
  render(<App />);

  await userEvent.click(await screen.findByRole("button", { name: /^Review:/ }));

  expect(await screen.findByRole("heading", { name: "made-up-resume.pdf" })).toBeTruthy();
});
