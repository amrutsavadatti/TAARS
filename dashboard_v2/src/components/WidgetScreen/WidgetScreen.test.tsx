// The server is a stand-in, and the key and person are made up.
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { embedCode, WidgetScreen } from "./WidgetScreen";
import { server } from "../../test/server";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("a new key is made only after confirming, and shown in the embed code", async () => {
  const fake = server({ "POST /api/v1/chat-key": [[201, { chat_key: "taars_chat_madeup" }]] });
  const user = userEvent.setup();
  render(<WidgetScreen ownerName="Maya Example" />);
  const start = () => screen.getByRole("button", { name: /Make a new key and show/ });

  await user.click(start());
  await user.click(screen.getByRole("button", { name: "Keep the current one" }));
  expect(fake).not.toHaveBeenCalled();
  await user.click(start());
  await user.click(screen.getByRole("button", { name: "Yes, make a new key" }));

  const code = await screen.findByText(/data-api-key="taars_chat_madeup"/);
  expect(code.textContent).toContain('data-owner-name="Maya Example"');
  expect(code.textContent).toContain("/widget/widget.iife.js");
});

test("a name can't break out of the embed code", () => {
  const code = embedCode("k", 'A "><script>x</script>', "http://localhost:5174");

  expect(code).not.toContain('"><script>x');
  expect(code).toContain("&quot;");
});
