import { type FormEvent, useEffect, useRef } from "react";

/** What the form is writing: a new answer, one for a gap, or a change. */
export interface Draft {
  question: string;
  answer: string;
  id?: string;
  gapId?: string;
}

export function AnswerForm(props: {
  draft: Draft;
  busy: boolean;
  error: string;
  onChange: (draft: Draft) => void;
  onSubmit: (event: FormEvent) => void;
  onCancel: () => void;
}) {
  const { draft, busy, error, onChange, onSubmit, onCancel } = props;
  const answerBox = useRef<HTMLTextAreaElement>(null);

  useEffect(() => answerBox.current?.focus(), []);

  return (
    <>
      <h1>{draft.id ? "Edit your answer" : "Write an answer"}</h1>
      <p>An answer is used as soon as you save it, so leave out anything you wouldn't tell a visitor.</p>
      <form onSubmit={onSubmit} noValidate>
        <label>
          Question
          <input
            maxLength={1000}
            value={draft.question}
            onChange={(e) => onChange({ ...draft, question: e.target.value })}
          />
        </label>
        <label>
          Answer
          <textarea
            ref={answerBox}
            rows={6}
            maxLength={4000}
            value={draft.answer}
            onChange={(e) => onChange({ ...draft, answer: e.target.value })}
          />
        </label>
        <div className="actions">
          <button type="button" onClick={onCancel}>Cancel</button>
          <button className="primary" disabled={busy}>{draft.id ? "Save change" : "Save answer"}</button>
        </div>
      </form>
      {error && <p role="alert">{error}</p>}
    </>
  );
}
