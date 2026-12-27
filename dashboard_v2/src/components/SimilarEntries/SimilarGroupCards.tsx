import { EditableItem } from "../EditableItem/EditableItem";
import { FACT_FIELDS } from "../EditableItem/fields";
import { useState } from "react";
import type { Combination, SimilarEntry, SimilarGroup } from "../../api/similar";
import { CombineForm } from "./CombineForm";

/** One set of entries that look like the same thing, side by side. */
export function SimilarGroupCards(props: {
  group: SimilarGroup;
  busy: boolean;
  onChange: (entry: SimilarEntry, values: object) => Promise<void>;
  onLeaveOut: (entries: SimilarEntry[]) => void;
  onKeepAll: (ids: string[]) => void;
  onCombine: (combination: Combination) => void;
}) {
  const { group, busy, onChange, onLeaveOut, onKeepAll, onCombine } = props;
  // All of them to begin with. Unticked ones stay as they are.
  const [unticked, setUnticked] = useState<string[]>([]);
  const [combining, setCombining] = useState(false);
  const chosen = group.entries.filter((e) => !unticked.includes(e.id));

  if (combining) {
    return (
      <div>
        <h2>Combine into one entry</h2>
        <p>Check what it should say. You can change anything.</p>
        <CombineForm
          entries={chosen}
          busy={busy}
          onCombine={onCombine}
          onCancel={() => setCombining(false)}
        />
      </div>
    );
  }

  return (
    <div>
      <h2>Are these the same thing?</h2>
      <p>Combine them, keep only one, or keep them separate. What differs is <mark>marked</mark>.</p>
      <ul className="items cards">
        {group.entries.map((entry) => {
          const part = (field: string, text: string) =>
            group.differs.includes(field) ? <mark>{text}</mark> : text;
          return (
            <EditableItem
              key={entry.id}
              name={`${entry.title} from ${entry.filename}`}
              item={entry}
              fields={FACT_FIELDS}
              onChange={(values) => onChange(entry, values)}
            >
              <label className="check">
                <input
                  type="checkbox"
                  aria-label={`Combine ${entry.title} from ${entry.filename}`}
                  checked={!unticked.includes(entry.id)}
                  onChange={(e) =>
                    setUnticked((now) =>
                      e.target.checked ? now.filter((id) => id !== entry.id) : [...now, entry.id],
                    )
                  }
                />
                Include when combining
              </label>
              <div className="muted">
                {entry.filename}
                {!entry.approved && " (not approved yet, so visitors don't see it)"}
              </div>
              <strong>{part("title", entry.title)}</strong>
              <div>{part("organization", entry.organization ?? "No organization")}</div>
              <div>
                {part("start_date", entry.start_date ?? "No start date")} to{" "}
                {part("end_date", entry.is_current ? "now" : (entry.end_date ?? "no end date"))}
              </div>
              {entry.summary && <div>{entry.summary}</div>}
              {entry.links.length > 0 && (
                <div className="muted">
                  Links, left out along with this entry: {entry.links.join(", ")}
                </div>
              )}
              <button
                disabled={busy}
                aria-label={`Keep only ${entry.title} from ${entry.filename}`}
                onClick={() => onLeaveOut(group.entries.filter((e) => e !== entry))}
              >
                Keep only this one
              </button>
            </EditableItem>
          );
        })}
      </ul>
      <div className="choose">
        <button
          className="primary"
          disabled={busy || chosen.length < 2}
          onClick={() => setCombining(true)}
        >
          Combine {chosen.length} entries
        </button>
        <button disabled={busy} onClick={() => onKeepAll(group.entries.map((e) => e.id))}>
          Keep separate
        </button>
      </div>
    </div>
  );
}
