// The server is a stand-in, and every question and project is made up.
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { server } from "../../test/server";
import { Analytics } from "./Analytics";
import { analyticsPath } from "./analyticsApi";

const days = [
  { date: "2026-12-26", questions: 1 },
  { date: "2026-12-27", questions: 3 },
];
const numbers = {
  days,
  chats: 2,
  questions: 4,
  answered: 2,
  partly: 1,
  unanswered: 1,
  asked_about: [{ kind: "project", name: "Parcel Tracker", count: 3 }],
  top_questions: [{ question: "Do they know <b>Kafka</b>?", count: 2 }],
};

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("the numbers, the days and what was asked are shown", async () => {
  server({ [`GET /api/v1${analyticsPath()}`]: [[200, numbers]] });

  const { container } = render(<Analytics active />);

  expect(await screen.findByText("75%")).toBeTruthy();
  expect(screen.getByText("Parcel Tracker")).toBeTruthy();
  expect(screen.getByText("Do they know <b>Kafka</b>?")).toBeTruthy(); // as plain text
  const columns = container.querySelectorAll<HTMLElement>(".column");
  expect([...columns].map((c) => c.style.height)).toEqual(["33.33333333333333%", "100%"]);
  expect(screen.getAllByRole("row")).toHaveLength(3);
});

test("with no visitors yet it says so, without a chart", async () => {
  server({ [`GET /api/v1${analyticsPath()}`]: [[200, { ...numbers, questions: 0 }]] });

  const { container } = render(<Analytics active />);

  expect(await screen.findByText(/No visitor questions yet/)).toBeTruthy();
  expect(container.querySelector(".columns")).toBeNull();
});
