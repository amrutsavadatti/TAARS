import { type FormEvent, useState } from "react";
import type { Combination, SimilarEntry } from "../../api/similar";

const DATE = /^(19|20)\d\d(-(0[1-9]|1[0-2]))?$/;
const unique = (values: (string | null)[]) => [...new Set(values.filter((v): v is string => !!v?.trim()))];

/** Every description and skill, once each. */
function joined(entries: SimilarEntry[]) {
  const skills = new Map(entries.flatMap((e) => e.skills).map((s) => [s.toLowerCase(), s]));
  return { summary: unique(entries.map((e) => e.summary)).join("\n"), skills: [...skills.values()] };
}

type Key = "title" | "organization" | "start_date" | "end_date";
const FIELDS: { key: Key; label: string }[] = [
  { key: "title", label: "Title" },
  { key: "organization", label: "Organization" },
  { key: "start_date", label: "Start (YYYY-MM)" },
  { key: "end_date", label: "End (YYYY-MM)" },
];

/** The one entry that several become, to check and edit before saving. */
export function CombineForm(props: {
  entries: SimilarEntry[];
  busy: boolean;
  onCombine: (combination: Combination) => void;
  onCancel: () => void;
}) {
  const { entries, busy, onCombine, onCancel } = props;
  const all = joined(entries);
  const offered = (key: Key) => unique(entries.map((e) => e[key]));
  const [form, setForm] = useState({
    title: offered("title")[0] ?? "",
    organization: offered("organization")[0] ?? "",
    start_date: offered("start_date")[0] ?? "",
    end_date: offered("end_date")[0] ?? "",
    is_current: entries.some((e) => e.is_current),
    skills: all.skills.join(", "),
    summary: all.summary,
  });
  const [error, setError] = useState("");
  const set = (change: Partial<typeof form>) => setForm({ ...form, ...change });

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!form.title.trim()) return setError("Give it a title.");
    const bad = [form.start_date, form.end_date].some((d) => d.trim() && !DATE.test(d.trim()));
    if (bad) return setError("Dates are written as YYYY or YYYY-MM.");
    setError("");
    onCombine({
      fact_ids: entries.map((e) => e.id),
      title: form.title.trim(),
      organization: form.organization.trim() || null,
      start_date: form.start_date.trim() || null,
      end_date: form.end_date.trim() || null,
      is_current: form.is_current,
      skills: form.skills.split(",").map((s) => s.trim()).filter(Boolean),
      summary: form.summary.trim() || null,
    });
  }

  return (
    <form className="combine" onSubmit={submit} noValidate>
      {FIELDS.map(({ key, label }) => (
        <div key={key}>
          <label>
            {label}
            <input value={form[key]} onChange={(e) => set({ [key]: e.target.value })} />
          </label>
          {offered(key).length > 1 && (
            <div className="choices">
              <span>They differ:</span>
              {offered(key).map((value) => (
                <button
                  type="button"
                  key={value}
                  aria-label={`Use ${label.split(" ")[0]} ${value}`}
                  aria-pressed={form[key] === value}
                  onClick={() => set({ [key]: value })}
                >
                  {value}
                </button>
              ))}
            </div>
          )}
        </div>
      ))}
      <label className="check">
        <input
          type="checkbox"
          checked={form.is_current}
          onChange={(e) => set({ is_current: e.target.checked })}
        />
        Still ongoing
      </label>
      <label>
        Skills, separated by commas
        <input value={form.skills} onChange={(e) => set({ skills: e.target.value })} />
      </label>
      <label className="wide">
        Description, joined from all of them
        <textarea
          rows={8}
          maxLength={4000}
          value={form.summary}
          onChange={(e) => set({ summary: e.target.value })}
        />
      </label>
      {error && <p role="alert" className="wide">{error}</p>}
      <div className="actions wide">
        <button type="button" onClick={onCancel}>Cancel</button>
        <button className="primary" disabled={busy}>Save combined entry</button>
      </div>
    </form>
  );
}
