import { type FormEvent, useCallback, useEffect, useRef, useState } from "react";
import {
  addAnswer,
  type Answer,
  changeAnswer,
  deleteAnswer,
  dismissGap,
  type Gap,
  listAnswers,
  listGaps,
} from "./answersApi";

/** What the form is writing: a new answer, one for a gap, or a change. */
interface Draft {
  question: string;
  answer: string;
  id?: string;
  gapId?: string;
}

const EMPTY: Draft = { question: "", answer: "" };

export function AnswersScreen({ active = true }: { active?: boolean }) {
  const [answers, setAnswers] = useState<Answer[] | null>(null);
  const [gaps, setGaps] = useState<Gap[]>([]);
  const [draft, setDraft] = useState<Draft>(EMPTY);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [confirming, setConfirming] = useState("");
  const answerBox = useRef<HTMLTextAreaElement>(null);

  const load = useCallback(async () => {
    try {
      const [found, unanswered] = await Promise.all([listAnswers(), listGaps()]);
      setAnswers(found);
      setGaps(unanswered);
      setError("");
    } catch (failure) {
      setError((failure as Error).message);
    }
  }, []);

  // Visitors may have asked something since this tab was last looked at.
  useEffect(() => {
    if (active) void load();
  }, [active, load]);

  /** Do one change, then show the lists as they now are. */
  async function run(work: () => Promise<unknown>) {
    setError("");
    setBusy(true);
    try {
      await work();
      await load();
      return true;
    } catch (failure) {
      setError((failure as Error).message);
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    const { question, answer, id, gapId } = draft;
    if (!question.trim() || !answer.trim()) return setError("Write both a question and an answer.");
    const saved = await run(() =>
      id ? changeAnswer(id, { question, answer }) : addAnswer(question, answer, gapId),
    );
    if (saved) setDraft(EMPTY);
  }

  function write(next: Draft) {
    setDraft(next);
    setError("");
    answerBox.current?.focus();
  }

  return (
    <>
      <h1>Your answers</h1>
      <p>
        Write what your documents don't say. An answer is used as soon as you save it, so leave out
        anything you wouldn't tell a visitor.
      </p>
      <form onSubmit={submit} noValidate>
        <label>
          Question
          <input
            maxLength={1000}
            value={draft.question}
            onChange={(e) => setDraft({ ...draft, question: e.target.value })}
          />
        </label>
        <label>
          Answer
          <textarea
            ref={answerBox}
            rows={4}
            maxLength={4000}
            value={draft.answer}
            onChange={(e) => setDraft({ ...draft, answer: e.target.value })}
          />
        </label>
        <div className="actions">
          {(draft.id || draft.gapId) && (
            <button type="button" onClick={() => write(EMPTY)}>Cancel</button>
          )}
          <button className="primary" disabled={busy}>{draft.id ? "Save change" : "Save answer"}</button>
        </div>
      </form>
      {error && <p role="alert">{error}</p>}

      <h2>Unanswered questions ({gaps.length})</h2>
      {gaps.length === 0 && <p className="muted">Nothing is waiting for an answer.</p>}
      <ul className="items">
        {gaps.map((gap) => (
          <li key={gap.id}>
            {/* Visitors wrote this. React shows it as plain text. */}
            <div className="view">{gap.question}</div>
            <div className="muted">Asked {gap.times_asked === 1 ? "once" : `${gap.times_asked} times`}</div>
            <div className="actions">
              <button
                aria-label={`Answer: ${gap.question}`}
                onClick={() => write({ question: gap.question, answer: "", gapId: gap.id })}
              >
                Answer
              </button>
              <button
                aria-label={`Dismiss: ${gap.question}`}
                disabled={busy}
                onClick={() => void run(() => dismissGap(gap.id))}
              >
                Dismiss
              </button>
            </div>
          </li>
        ))}
      </ul>

      <h2>Saved answers ({answers?.length ?? 0})</h2>
      {answers?.length === 0 && <p className="muted">You haven't written any yet.</p>}
      <ul className="items">
        {answers?.map((entry) => (
          <li key={entry.id} className={entry.active ? undefined : "excluded"}>
            <div className="view">
              <strong>{entry.question}</strong>
              <br />
              {entry.answer}
            </div>
            <div className="actions">
              <label className="check">
                <input
                  type="checkbox"
                  aria-label={`Use: ${entry.question}`}
                  checked={entry.active}
                  disabled={busy}
                  onChange={(e) => void run(() => changeAnswer(entry.id, { active: e.target.checked }))}
                />
                Use this
              </label>
              <button
                aria-label={`Edit: ${entry.question}`}
                onClick={() => write({ id: entry.id, question: entry.question, answer: entry.answer })}
              >
                Edit
              </button>
              {confirming === entry.id ? (
                <>
                  <button
                    className="danger"
                    onClick={() => {
                      setConfirming("");
                      if (draft.id === entry.id) setDraft(EMPTY);
                      void run(() => deleteAnswer(entry.id));
                    }}
                  >
                    Yes, delete
                  </button>
                  <button onClick={() => setConfirming("")}>Keep</button>
                </>
              ) : (
                <button aria-label={`Delete: ${entry.question}`} onClick={() => setConfirming(entry.id)}>
                  Delete
                </button>
              )}
            </div>
          </li>
        ))}
      </ul>
    </>
  );
}
