import { type FormEvent, useCallback, useEffect, useState } from "react";
import { type Field, loadProfile, type Profile, saveProfile } from "../../api/profile";
import { Tabs } from "../Tabs/Tabs";
import { FieldRow } from "./FieldRow";

type Message = { kind: "saved" } | { kind: "error"; text: string } | null;

export function ProfileScreen({ onSaved }: { onSaved?: (name: string) => void }) {
  const [profile, setProfile] = useState<Profile | null>(null);
  const [loadError, setLoadError] = useState("");
  const [changed, setChanged] = useState(false);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<Message>(null);
  const [step, setStep] = useState(0);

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

  const groups = [...new Set(profile.fields.map((f) => f.group))];
  const group = groups[step];
  const last = step === groups.length - 1;

  function go(next: number) {
    setStep(next);
    setMessage(null);
  }

  /** Saves what has changed, then moves on. */
  async function submit(event: FormEvent) {
    event.preventDefault();
    setMessage(null);
    if (changed) {
      setSaving(true);
      try {
        const saved = await saveProfile(profile!);
        setProfile(saved);
        const name = saved.fields.find((f) => f.key === "name")?.value;
        if (name) onSaved?.(name);
        setChanged(false);
      } catch (error) {
        setMessage({ kind: "error", text: (error as Error).message });
        return;
      } finally {
        setSaving(false);
      }
      setMessage({ kind: "saved" });
    }
    if (!last) setStep(step + 1);
  }

  return (
    <>
      <h1>Your profile</h1>
      <p>
        Visitors are only told what you switch on. A detail that is also in an approved document can
        still be quoted from there.
      </p>
      <Tabs
        label="Profile steps"
        tabs={groups.map((name) => ({ id: name, name }))}
        current={group}
        onChange={(name) => go(groups.indexOf(name))}
      />
      <form onSubmit={submit} noValidate>
        <fieldset disabled={saving}>
          <legend className="sr-only">{group}</legend>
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
        <div className="save">
          {step > 0 && <button type="button" onClick={() => go(step - 1)}>Back</button>}
          <button className="primary" disabled={saving || (last && !changed)}>
            {saving ? "Saving…" : last ? "Save" : changed ? "Save and next" : "Next"}
          </button>
          <span className="muted">Step {step + 1} of {groups.length}</span>
          {message?.kind === "saved" && <span role="status">Saved.</span>}
          {message?.kind === "error" && <p role="alert">{message.text}</p>}
          {changed && !message && <span className="muted">Unsaved changes</span>}
        </div>
      </form>
    </>
  );
}
