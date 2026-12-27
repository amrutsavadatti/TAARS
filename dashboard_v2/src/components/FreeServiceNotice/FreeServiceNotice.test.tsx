// The server is a stand-in.
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { server } from "../../test/server";
import { FreeServiceNotice, MODEL_CHANGED } from "./FreeServiceNotice";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("it warns until the owner picks their own model", async () => {
  server({
    "GET /api/v1/model": [
      [200, { provider: "", free_service: "NVIDIA" }],
      [200, { provider: "groq", free_service: "NVIDIA" }],
    ],
  });
  render(<FreeServiceNotice />);
  expect(await screen.findByText(/NVIDIA's free service/)).toBeTruthy();

  window.dispatchEvent(new Event(MODEL_CHANGED));

  await waitFor(() => expect(screen.queryByText(/free service/)).toBeNull());
});
