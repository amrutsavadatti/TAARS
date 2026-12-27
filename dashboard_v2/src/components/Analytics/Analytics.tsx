import { useEffect, useState } from "react";
import { type Analytics as Numbers, getAnalytics } from "./analyticsApi";
import { DailyQuestions } from "./DailyQuestions";

function Ranked(props: { title: string; items: { name: string; count: number }[]; none: string }) {
  return (
    <div>
      <h3>{props.title}</h3>
      {props.items.length === 0 && <p className="muted">{props.none}</p>}
      <ol className="ranked">
        {props.items.map((item) => (
          <li key={item.name}>
            <span>{item.name}</span>
            <span className="muted">{item.count}×</span>
          </li>
        ))}
      </ol>
    </div>
  );
}

/** What visitors asked in the last 30 days. */
export function Analytics({ active }: { active: boolean }) {
  const [numbers, setNumbers] = useState<Numbers | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!active) return;
    getAnalytics().then(
      (found) => {
        setNumbers(found);
        setError("");
      },
      (failure: Error) => setError(failure.message),
    );
  }, [active]);

  const answered = numbers?.questions
    ? Math.round(((numbers.answered + numbers.partly) / numbers.questions) * 100)
    : 0;

  return (
    <section className="analytics">
      <h2>Visitors, last 30 days</h2>
      {error && <p role="alert">Couldn't load the numbers. {error}</p>}
      {numbers && numbers.questions === 0 && (
        <p className="muted">No visitor questions yet. Your own tries in the dashboard aren't counted.</p>
      )}
      {numbers && numbers.questions > 0 && (
        <>
          <div className="tiles">
            <div>
              <span>Chats</span>
              <strong>{numbers.chats}</strong>
            </div>
            <div>
              <span>Questions</span>
              <strong>{numbers.questions}</strong>
            </div>
            <div>
              <span>Answered</span>
              <strong>{answered}%</strong>
              <small>
                {numbers.answered} fully, {numbers.partly} partly, {numbers.unanswered} not
              </small>
            </div>
          </div>
          <DailyQuestions days={numbers.days} />
          <div className="lists">
            <Ranked
              title="Most asked about"
              none="No job or project has come up yet."
              items={numbers.asked_about}
            />
            <Ranked
              title="Top questions"
              none="Nothing yet."
              items={numbers.top_questions.map((q) => ({ name: q.question, count: q.count }))}
            />
          </div>
        </>
      )}
    </section>
  );
}
