// The server is a stand-in, and the colours are made up.
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { WidgetColors } from "./WidgetColors";
import { server } from "../../test/server";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const NONE = { primary: "", background: "", text: "" };

test("colours are saved, and unreadable ones are pointed out", async () => {
  const chosen = { primary: "", background: "#101010", text: "" };
  const fake = server({
    "GET /api/v1/colors": [[200, NONE]],
    "PUT /api/v1/colors": [[200, chosen]],
  });
  const user = userEvent.setup();
  render(<WidgetColors />);

  await user.type(screen.getByLabelText("Background"), "#101010");
  expect(screen.getByRole("alert").textContent).toContain("hard to read");
  await user.click(screen.getByRole("button", { name: "Save colours" }));

  expect((await screen.findByRole("status")).textContent).toContain("Saved");
  expect(JSON.parse(fake.mock.calls[1][1].body as string)).toEqual(chosen);
});
