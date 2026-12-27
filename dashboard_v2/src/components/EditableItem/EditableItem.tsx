import { type FormEvent, type ReactNode, useState } from "react";

export interface FieldSpec {
  name: string;
  label: string;
  type?: "text" | "textarea" | "checkbox" | "list" | "date";
  /** An empty value clears the field, instead of being refused. */
  clearable?: boolean;
}

type Values = Record<string, string | boolean>;
const DATE = /^(19|20)\d\d(-(0[1-9]|1[0-2]))?$/;

function toForm(item: object, fields: FieldSpec[]): Values {
  const source = item as Record<string, unknown>;
  return Object.fromEntries(
    fields.map((f) => {
      const value = source[f.name];
      if (f.type === "checkbox") return [f.name, Boolean(value)];
      return [f.name, Array.isArray(value) ? value.join(", ") : String(value ?? "")];
    }),
  );
}

/** Only what was changed, so that saving can't undo anything else. */
function changes(before: Values, after: Values, fields: FieldSpec[]) {
  const changed: Record<string, unknown> = {};
  for (const f of fields) {
    const value = after[f.name];
    if (value === before[f.name]) continue;
    if (typeof value === "boolean") changed[f.name] = value;
    else if (f.type === "list") {
      changed[f.name] = value.split(",").map((s) => s.trim()).filter(Boolean);
    } else changed[f.name] = !value.trim() && f.clearable ? null : value.trim();
  }
  return changed;
}

/** One extracted item: shown, with a switch to leave it out and a form to correct it. */
export function EditableItem(props: {
  name: string;
  item: { excluded: boolean };
  fields: FieldSpec[];
  children: ReactNode;
  hidden?: boolean;
  onChange: (change: object) => Promise<void>;
}) {
  const { name, item, fields, children, onChange } = props;
  const [form, setForm] = useState<Values | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function send(change: object) {
    setError("");
    setBusy(true);
    try {
      await onChange(change);
      setForm(null);
    } catch (failure) {
      setError((failure as Error).message);
    } finally {
      setBusy(false);
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    const badDate = fields.find((f) => f.type === "date" && form![f.name] && !DATE.test(String(form![f.name])));
    if (badDate) return setError(`${badDate.label}: use YYYY or YYYY-MM.`);
    const change = changes(toForm(item, fields), form!, fields);
    if (Object.keys(change).length === 0) return setForm(null);
    void send(change);
  }

  return (
    <li className={item.excluded ? "editable excluded" : "editable"} hidden={props.hidden}>
      {form ? (
        <form onSubmit={submit}>
          {fields.map((f) => {
            const set = (value: string | boolean) => setForm({ ...form, [f.name]: value });
            if (f.type === "checkbox") {
              return (
                <label key={f.name} className="check">
                  <input type="checkbox" checked={Boolean(form[f.name])} onChange={(e) => set(e.target.checked)} />
                  {f.label}
                </label>
              );
            }
            const Input = f.type === "textarea" ? "textarea" : "input";
            return (
              <label key={f.name}>
                {f.label}
                <Input
                  value={String(form[f.name])}
                  rows={f.type === "textarea" ? (f.name === "content" ? 10 : 3) : undefined}
                  onChange={(e: { target: { value: string } }) => set(e.target.value)}
                />
              </label>
            );
          })}
          <div className="actions">
            <button type="button" onClick={() => (setForm(null), setError(""))}>Cancel</button>
            <button className="primary" disabled={busy}>Save correction</button>
          </div>
        </form>
      ) : (
        <>
          <div className="view">{children}</div>
          <div className="actions">
            <label className="check">
              <input
                type="checkbox"
                aria-label={`Use ${name}`}
                checked={!item.excluded}
                disabled={busy}
                onChange={(e) => void send({ excluded: !e.target.checked })}
              />
              Use this
            </label>
            <button aria-label={`Edit ${name}`} onClick={() => setForm(toForm(item, fields))}>Edit</button>
          </div>
        </>
      )}
      {error && <p role="alert">{error}</p>}
    </li>
  );
}
