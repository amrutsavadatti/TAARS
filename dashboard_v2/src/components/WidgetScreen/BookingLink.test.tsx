// The server is a stand-in, and the link is made up.
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { BookingLink } from "./BookingLink";
import { server } from "../../test/server";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("the booking link is shown and saved", async () => {
  const link = "https://example.com/maya/intro";
  const fake = server({
    "GET /api/v1/booking": [[200, { url: "" }]],
    "PUT /api/v1/booking": [[200, { url: link }]],
  });
  const user = userEvent.setup();
  render(<BookingLink />);

  await user.type(screen.getByLabelText("Booking link"), link);
  await user.click(screen.getByRole("button", { name: "Save link" }));

  expect((await screen.findByRole("status")).textContent).toContain("Saved");
  expect(JSON.parse(fake.mock.calls[1][1].body as string)).toEqual({ url: link });
});
