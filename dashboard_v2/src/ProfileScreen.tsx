import { type FormEvent, useCallback, useEffect, useState } from "react";
import { type Field, loadProfile, type Profile, saveProfile } from "./profileApi";

type Message = { kind: "saved" } | { kind: "error"; text: string } | null;

export function ProfileScreen() {
  const [profile, setProfile] = useState<Profile | null>(null);
  const [loadError, setLoadError] = useState("");
  const [changed, setChanged] = useState(false);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<Message>(null);

  const load = useCallback(async () => {
    setLoadError("");
    try {
      setProfile(await loadProfile());
    } catch (error) {
      setLoadError((error as Error).message);
    }
  }, []);

  useEffect(() => void load(), [load]);

  // Ask before a reload or a closed tab throws away what was typed.
  useEffect(() => {
    if (!changed) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [changed]);

  // No form until the saved answers are here: saving a blank one would erase them.
  if (!profile) {
    if (!loadError) return <p className="status">Loading your profile…</p>;
    return (
      <>
        <p role="alert">{loadError}</p>
        <button onClick={() => void load()}>Try again</button>
      </>
    );
  }

  function edit(next: Profile) {
    setProfile(next);
    setChanged(true);
    setMessage(null);
  }

  function editField(key: string, change: Partial<Field>) {
    const fields = profile!.fields.map((f) => {
      if (f.key !== key) return f;
      const next = { ...f, ...change };
      // Filling a field in shares it, and emptying it stops that. Editing text
      // that is already there leaves the owner's choice alone.
      if (change.value !== undefined && !f.value.trim() !== !next.value.trim()) {
        next.share = !!next.value.trim();
      }
      return next;
    });
    edit({ ...profile!, fields });
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    setSaving(true);
    setMessage(null);
    try {
      setProfile(await saveProfile(profile!));
      setChanged(false);
      setMessage({ kind: "saved" });
    } catch (error) {
      setMessage({ kind: "error", text: (error as Error).message });
    } finally {
      setSaving(false);
    }
  }

  const groups = [...new Set(profile.fields.map((f) => f.group))];

  return (
    <>
      <h1>Your profile</h1>
      <p>
        Visitors are only told what you switch on. A detail that is also in an approved document can
        still be quoted from there.
      </p>
      <form onSubmit={submit} noValidate>
        <fieldset disabled={saving} className="groups">
          {groups.map((group) => (
            <fieldset key={group}>
              <legend>{group}</legend>
              {profile.fields.some((f) => f.group === group && f.logistics) && (
                <label className="check">
                  <input
                    type="checkbox"
                    checked={profile.answerLogistics}
                    onChange={(e) => edit({ ...profile, answerLogistics: e.target.checked })}
                  />
                  Answer questions about salary, visa, notice period and relocation
                </label>
              )}
              {profile.fields
                .filter((f) => f.group === group)
                .map((field) => (
                  <FieldRow
                    key={field.key}
                    field={field}
                    blocked={field.logistics && !profile.answerLogistics}
                    onChange={(change) => editField(field.key, change)}
                  />
                ))}
            </fieldset>
          ))}
        </fieldset>
        <div className="save">
          <button className="primary" disabled={saving || !changed}>{saving ? "Saving…" : "Save"}</button>
          {message?.kind === "saved" && <span role="status">Saved.</span>}
          {message?.kind === "error" && <p role="alert">{message.text}</p>}
          {changed && !message && <span>Unsaved changes</span>}
        </div>
      </form>
    </>
  );
}

function FieldRow(props: {
  field: Field;
  /** Shared or not, visitors aren't told while the logistics opt-in is off. */
  blocked: boolean;
  onChange: (change: Partial<Field>) => void;
}) {
  const { field, blocked, onChange } = props;
  const id = `field-${field.key}`;
  const input = {
    id,
    value: field.value,
    maxLength: field.max_length,
    onChange: (e: { target: { value: string } }) => onChange({ value: e.target.value }),
  };
  return (
    <div className="field">
      <label htmlFor={id}>{field.label}</label>
      {field.kind === "text" ? (
        <textarea rows={3} {...input} />
      ) : (
        <input inputMode={field.kind === "email" ? "email" : "text"} {...input} />
      )}
      <label className="check">
        <input
          type="checkbox"
          aria-label={`Share ${field.label}`}
          checked={field.share}
          onChange={(e) => onChange({ share: e.target.checked })}
        />
        Share
        {blocked && field.share && <em> (not told until the option above is on)</em>}
      </label>
    </div>
  );
}
