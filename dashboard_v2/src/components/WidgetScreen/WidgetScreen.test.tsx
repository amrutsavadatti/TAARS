// The server is a stand-in, and the key and person are made up.
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { WidgetScreen } from "./WidgetScreen";
import { server } from "../../test/server";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("a new key is made only after confirming, and shown in the embed code", async () => {
  const fake = server({
    "GET /api/v1/avatar": [[200, { image: "" }]],
    "GET /api/v1/booking": [[200, { url: "" }]],
    "GET /api/v1/colors": [[200, { primary: "", background: "", text: "" }]],
    "POST /api/v1/chat-key": [[201, { chat_key: "taars_chat_madeup" }]],
  });
  const user = userEvent.setup();
  render(<WidgetScreen />);
  const start = () => screen.getByRole("button", { name: /Make a new key and show/ });

  await user.click(start());
  await user.click(screen.getByRole("button", { name: "Keep the current one" }));
  expect(fake).toHaveBeenCalledTimes(3); // only the saved settings were asked for
  await user.click(start());
  await user.click(screen.getByRole("button", { name: "Yes, make a new key" }));

  const code = await screen.findByText(/data-api-key="taars_chat_madeup"/);
  expect(code.textContent).not.toContain("data-owner-name");
  expect(code.textContent).toContain("/widget/widget.iife.js");
});
