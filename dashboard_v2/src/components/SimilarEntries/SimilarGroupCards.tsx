import { EditableItem } from "../EditableItem/EditableItem";
import { FACT_FIELDS } from "../EditableItem/fields";
import type { SimilarEntry, SimilarGroup } from "../../api/similar";

/** One set of entries that look like the same thing, side by side. */
export function SimilarGroupCards(props: {
  group: SimilarGroup;
  busy: boolean;
  onChange: (entry: SimilarEntry, values: object) => Promise<void>;
  onLeaveOut: (entries: SimilarEntry[]) => void;
  onKeepAll: (ids: string[]) => void;
}) {
  const { group, busy, onChange, onLeaveOut, onKeepAll } = props;
  return (
    <div>
      <h2>Are these the same thing?</h2>
      <p>Keep one, correct it, or keep them all. What differs is <mark>marked</mark>.</p>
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
      <button
        disabled={busy}
        onClick={() => onKeepAll(group.entries.map((e) => e.id))}
      >
        Keep {group.entries.length === 2 ? "both" : "all"}, they're different
      </button>
    </div>
  );
}
