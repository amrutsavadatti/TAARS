import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { App } from "../App/App";
import { emptyDashboard, server } from "../../test/server";

const script = () => document.querySelector<HTMLScriptElement>("script[data-api-key]");

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("the widget is loaded only while signed in, without a real key", async () => {
  server({
    "GET /api/v1/me": [[200, { name: "Maya Example", email: "maya@example.com" }]],
    "POST /api/v1/logout": [[204]],
    ...emptyDashboard(),
  });
  render(<App />);
  await screen.findByRole("button", { name: "Sign out" });

  expect(script()!.getAttribute("src")).toBe("/widget/widget.iife.js");
  expect(script()!.dataset.apiKey).toBe("preview");
  expect(script()!.dataset.ownerName).toBe("Maya Example");
  // What the widget itself would have added to the page.
  document.body.appendChild(document.createElement("career-assistant-widget"));

  await userEvent.click(screen.getByRole("button", { name: "Sign out" }));

  await screen.findByRole("heading", { name: "Sign in" });
  expect(script()).toBeNull();
  expect(document.querySelector("career-assistant-widget")).toBeNull();
});
