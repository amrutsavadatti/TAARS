import { type FormEvent, useEffect, useState } from "react";
import { request } from "../../api/client";

type Colors = Record<"primary" | "background" | "text", string>;

const DEFAULTS: Colors = { primary: "#2563eb", background: "#ffffff", text: "#111827" };
const FIELDS: [keyof Colors, string][] = [
  ["primary", "Accent"],
  ["background", "Background"],
  ["text", "Text"],
];
const NONE: Colors = { primary: "", background: "", text: "" };
const HEX = /^#[0-9a-f]{6}$/i;

function contrast(a: string, b: string) {
  const light = (hex: string) =>
    [1, 3, 5]
      .map((start) => parseInt(hex.slice(start, start + 2), 16) / 255)
      .map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4))
      .reduce((sum, c, i) => sum + c * [0.2126, 0.7152, 0.0722][i], 0);
  const [high, low] = [light(a), light(b)].sort((x, y) => y - x);
  return (high + 0.05) / (low + 0.05);
}

export function WidgetColors() {
  const [colors, setColors] = useState<Colors>(NONE);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(true); // until the saved colours have arrived

  useEffect(() => {
    request<Colors>("GET", "/colors")
      .then(setColors)
      .catch((failure: Error) => setError(failure.message))
      .finally(() => setBusy(false));
  }, []);

  async function save(next: Colors) {
    setError("");
    setNotice("");
    setBusy(true);
    try {
      setColors(await request<Colors>("PUT", "/colors", next));
      setNotice("Saved. Close and reopen the chat to see it.");
    } catch (failure) {
      setError((failure as Error).message);
    } finally {
      setBusy(false);
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    void save(colors);
  }

  // What the visitor will see, with defaults where nothing valid is typed.
  const shown = (name: keyof Colors) => (HEX.test(colors[name]) ? colors[name] : DEFAULTS[name]);
  const hardToRead = contrast(shown("text"), shown("background")) < 4.5;
  const faintAccent = contrast(shown("primary"), shown("background")) < 3;

  return (
    <form onSubmit={submit}>
      <h2>Colours</h2>
      <p className="muted">
        Use your website's colours so the chat looks part of it. Leave one empty to keep the usual
        colour.
      </p>
      {FIELDS.map(([name, label]) => (
        <div key={name} className="flex items-end gap-2">
          <label className="flex-1">
            {label}
            <input
              type="text"
              placeholder={DEFAULTS[name]}
              pattern="#[0-9a-fA-F]{6}"
              title="A colour like #2563eb"
              value={colors[name]}
              onChange={(event) => setColors({ ...colors, [name]: event.target.value.trim() })}
            />
          </label>
          <input
            type="color"
            aria-label={`Pick ${label.toLowerCase()} colour`}
            className="h-9 w-12 cursor-pointer"
            value={shown(name)}
            onChange={(event) => setColors({ ...colors, [name]: event.target.value })}
          />
        </div>
      ))}
      {hardToRead && <p role="alert">The text will be hard to read on that background.</p>}
      {faintAccent && <p role="alert">The accent colour will barely show on that background.</p>}
      <button disabled={busy}>Save colours</button>
      <button type="button" disabled={busy} onClick={() => save(NONE)}>
        Use the usual colours
      </button>
      {notice && <p role="status">{notice}</p>}
      {error && <p role="alert">{error}</p>}
    </form>
  );
}
