// The server is a stand-in, and the key and model are made up.
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { server } from "../../test/server";
import { ModelScreen } from "./ModelScreen";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const start = {
  providers: [{ id: "groq", name: "Groq" }],
  provider: "",
  model: "",
  available: true,
};

test("a model is chosen and saved, and the key is cleared from the screen", async () => {
  const fake = server({
    "GET /api/v1/model": [[200, start]],
    "PUT /api/v1/model": [[200, { ...start, provider: "groq", model: "made-up-model" }]],
  });
  const user = userEvent.setup();
  render(<ModelScreen />);

  await user.selectOptions(await screen.findByLabelText("Provider"), "groq");
  await user.type(screen.getByLabelText("Model name"), "made-up-model");
  await user.type(screen.getByLabelText("API key"), "made-up-key");
  await user.click(screen.getByRole("button", { name: "Test and save" }));

  expect((await screen.findByRole("status")).textContent).toBe("Tested and saved.");
  expect(screen.getByLabelText<HTMLInputElement>("API key").value).toBe("");
  expect(JSON.parse(fake.mock.calls[1][1].body as string)).toEqual({
    provider: "groq",
    model: "made-up-model",
    api_key: "made-up-key",
  });
});
