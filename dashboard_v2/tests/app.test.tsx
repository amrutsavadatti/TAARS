// Every account here is made up, and the server is a stand-in for fetch.
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { App } from "../src/App";
import { request } from "../src/api";

const account = { name: "Maya Example", email: "maya@example.com" };
type Reply = [status: number, body?: unknown];

/** Answers each "METHOD path" in turn with the replies listed for it. */
function server(replies: Record<string, Reply[]>) {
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

const signedOut: Reply = [401, { detail: "Sign in first." }];

async function typeAndSubmit(password: string) {
  const user = userEvent.setup();
  await user.type(await screen.findByLabelText("Email"), account.email);
  await user.type(screen.getByLabelText("Password"), password);
  await user.click(screen.getByRole("button", { name: "Sign in" }));
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("a signed-out visitor sees only the sign-in screen", async () => {
  server({ "GET /api/v1/me": [signedOut] });

  render(<App />);

  expect(await screen.findByRole("heading", { name: "Sign in" })).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Sign out" })).toBeNull();
  expect(screen.queryByText(/Welcome/)).toBeNull();
});

test("signing in shows the dashboard and signing out hides it", async () => {
  const fake = server({
    "GET /api/v1/me": [signedOut],
    "POST /api/v1/login": [[200, account]],
    "POST /api/v1/logout": [[204]],
  });
  render(<App />);

  await typeAndSubmit("made-up-password-1");
  expect(await screen.findByRole("heading", { name: "Welcome, Maya Example" })).toBeTruthy();
  await userEvent.click(screen.getByRole("button", { name: "Sign out" }));

  expect(await screen.findByRole("heading", { name: "Sign in" })).toBeTruthy();
  const [, login, logout] = fake.mock.calls;
  for (const [, init] of [login, logout]) {
    expect(init.headers).toMatchObject({ "X-Requested-With": "taars-dashboard" });
  }
});

test("a wrong password says why and stays on the sign-in screen", async () => {
  server({
    "GET /api/v1/me": [signedOut],
    "POST /api/v1/login": [[401, { detail: "Wrong email or password." }]],
  });
  render(<App />);

  await typeAndSubmit("not-the-password");

  expect((await screen.findByRole("alert")).textContent).toBe("Wrong email or password.");
  expect(screen.getByRole("button", { name: "Sign in" })).toBeTruthy();
});

test("a login that ends on any request returns to the sign-in screen", async () => {
  server({
    "GET /api/v1/me": [[200, account]],
    "GET /api/v1/documents": [signedOut],
  });
  render(<App />);
  await screen.findByRole("button", { name: "Sign out" });

  await expect(request("GET", "/documents")).rejects.toThrow("Sign in first.");

  expect(await screen.findByRole("heading", { name: "Sign in" })).toBeTruthy();
});

test("a failed sign-out says the visitor is still signed in", async () => {
  server({ "GET /api/v1/me": [[200, account]], "POST /api/v1/logout": [[500]] });
  render(<App />);

  await userEvent.click(await screen.findByRole("button", { name: "Sign out" }));

  expect((await screen.findByRole("alert")).textContent).toContain("still signed in");
});
