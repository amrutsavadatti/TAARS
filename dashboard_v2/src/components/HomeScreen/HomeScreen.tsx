import { useCallback, useEffect, useState } from "react";
import { listGaps } from "../../api/answers";
import { type Document, listDocuments } from "../../api/documents";
import { loadProfile } from "../../api/profile";
import { getLeftOvers, getSimilar } from "../../api/similar";
import { Analytics } from "../Analytics/Analytics";

/** Somewhere Home can send the owner. */
export type Destination =
  | { to: "profile" }
  | { to: "documents" }
  | { to: "answers" }
  | { to: "settle" }
  | { to: "review"; id: string };

interface Task {
  key: string;
  text: string;
  button: string;
  go: Destination;
}

const many = (n: number, one: string, more: string) => `${n} ${n === 1 ? one : more}`;

async function findTasks(): Promise<Task[]> {
  const [documents, groups, texts, gaps, profile] = await Promise.all([
    listDocuments(),
    getSimilar(),
    getLeftOvers(),
    listGaps(),
    loadProfile(),
  ]);
  const tasks: Task[] = [];
  const add = (key: string, text: string, button: string, go: Destination) =>
    tasks.push({ key, text, button, go });
  const file = (d: Document) => d.filename;

  for (const d of documents.filter((d) => d.status === "done" && !d.approved_at)) {
    add(d.id, `${file(d)} is waiting for your approval`, "Review", { to: "review", id: d.id });
  }
  for (const d of documents.filter((d) => d.status === "failed")) {
    add(d.id, `${file(d)} couldn't be read`, "Open", { to: "documents" });
  }
  if (groups.length) {
    const text = many(groups.length, "set of similar entries", "sets of similar entries");
    add("similar", `${text} to settle`, "Settle", { to: "settle" });
  }
  if (texts.length) {
    add("texts", `${many(texts.length, "text section", "text sections")} to check`, "Check", { to: "settle" });
  }
  if (gaps.length) {
    const text = many(gaps.length, "question", "questions");
    add("gaps", `${text} your assistant couldn't answer`, "Answer", { to: "answers" });
  }
  if (!documents.length) {
    add("upload", "Upload a resume so your assistant has something to say", "Upload", { to: "documents" });
  }
  // The name is always filled in, from the account.
  if (profile.fields.every((f) => f.key === "name" || !f.value)) {
    add("profile", "Your profile is empty", "Fill in", { to: "profile" });
  }
  return tasks;
}

export function HomeScreen(props: {
  name: string;
  active: boolean;
  onGo: (destination: Destination) => void;
}) {
  const { name, active, onGo } = props;
  const [tasks, setTasks] = useState<Task[] | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setError("");
    try {
      setTasks(await findTasks());
    } catch (failure) {
      setError((failure as Error).message);
    }
  }, []);

  // Looked at again, so that what has been dealt with is gone.
  useEffect(() => {
    if (active) void load();
  }, [active, load]);

  return (
    <>
      <h1>Hello, {name}</h1>
      <h2>Needs your attention</h2>
      {error && (
        <p role="alert">
          {error} <button onClick={() => void load()}>Try again</button>
        </p>
      )}
      {!tasks && !error && <p className="muted">Looking…</p>}
      {tasks?.length === 0 && <p>Nothing right now. Try the chat in the corner.</p>}
      <ul className="tasks">
        {tasks?.map((task) => (
          <li key={task.key}>
            <span>{task.text}</span>
            <button aria-label={`${task.button}: ${task.text}`} onClick={() => onGo(task.go)}>
              {task.button}
            </button>
          </li>
        ))}
      </ul>
      <Analytics active={active} />
    </>
  );
}
