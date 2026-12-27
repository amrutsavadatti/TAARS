// The server is a stand-in, and the picture is made up.
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { server } from "../../test/server";
import { WidgetAvatar } from "./WidgetAvatar";

// The test browser can't draw.
vi.mock("./toSquarePng", () => ({ toSquarePng: async () => "data:image/png;base64,bWFkZXVw" }));

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("a chosen picture is saved and shown", async () => {
  const image = "data:image/png;base64,bWFkZXVw";
  const fake = server({
    "GET /api/v1/avatar": [[200, { image: "" }]],
    "PUT /api/v1/avatar": [[200, { image }]],
  });
  const user = userEvent.setup();
  render(<WidgetAvatar />);
  const input = screen.getByLabelText<HTMLInputElement>("Choose a picture");
  await vi.waitFor(() => expect(input.disabled).toBe(false));

  await user.upload(input, new File(["x"], "me.png", { type: "image/png" }));

  expect((await screen.findByRole("img")).getAttribute("src")).toBe(image);
  expect(JSON.parse(fake.mock.calls[1][1].body as string)).toEqual({ image });
});
