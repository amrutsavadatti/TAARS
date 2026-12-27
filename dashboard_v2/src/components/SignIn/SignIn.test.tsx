// The server is a stand-in, and the person is made up.
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { server } from "../../test/server";
import { SignIn } from "./SignIn";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("someone new can create an account", async () => {
  const account = { name: "Maya Example", email: "maya@example.com" };
  const fake = server({ "POST /api/v1/signup": [[200, account]] });
  const onSignedIn = vi.fn();
  const user = userEvent.setup();
  render(<SignIn onSignedIn={onSignedIn} />);

  await user.click(screen.getByRole("button", { name: "Create an account" }));
  await user.type(screen.getByLabelText("Your name"), account.name);
  await user.type(screen.getByLabelText("Email"), account.email);
  await user.type(screen.getByLabelText("Password"), "made-up-password-1");
  await user.click(screen.getByRole("button", { name: "Create account" }));

  expect(onSignedIn).toHaveBeenCalledWith(account);
  expect(JSON.parse(fake.mock.calls[0][1].body as string).name).toBe(account.name);
});
