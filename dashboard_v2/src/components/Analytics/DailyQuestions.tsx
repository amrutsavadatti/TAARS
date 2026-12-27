/** "2026-12-27" as "27 Dec", without a time zone moving it to another day. */
export const shortDate = (date: string) =>
  new Date(`${date}T00:00:00`).toLocaleDateString(undefined, { day: "numeric", month: "short" });

const count = (n: number) => `${n} ${n === 1 ? "question" : "questions"}`;

/** One column a day. Hover for the figure; the table holds the same numbers. */
export function DailyQuestions({ days }: { days: { date: string; questions: number }[] }) {
  const most = Math.max(1, ...days.map((d) => d.questions));
  return (
    <figure className="daily">
      <figcaption>
        Questions per day <span className="muted">(most in a day: {most})</span>
      </figcaption>
      <div className="columns" aria-hidden="true">
        {days.map((day) => (
          <div key={day.date} className="slot" data-tip={`${shortDate(day.date)}: ${count(day.questions)}`}>
            {day.questions > 0 && (
              <div className="column" style={{ height: `${(day.questions / most) * 100}%` }} />
            )}
          </div>
        ))}
      </div>
      <div className="axis muted" aria-hidden="true">
        <span>{shortDate(days[0].date)}</span>
        <span>Today</span>
      </div>
      <details>
        <summary className="muted">Show as a table</summary>
        <table>
          <thead>
            <tr>
              <th>Day</th>
              <th>Questions</th>
            </tr>
          </thead>
          <tbody>
            {days.filter((d) => d.questions > 0).map((d) => (
              <tr key={d.date}>
                <td>{shortDate(d.date)}</td>
                <td>{d.questions}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </figure>
  );
}
