import { EditableItem } from "./EditableItem";
import { CHUNK_FIELDS } from "./fields";
import type { LeftOver, Wording } from "./similarApi";

function say(w: Wording) {
  const end = w.is_current ? "now" : (w.end_date ?? "?");
  const dates = w.start_date || w.end_date || w.is_current ? `, ${w.start_date ?? "?"} to ${end}` : "";
  return `${w.title}${w.organization ? ` at ${w.organization}` : ""}${dates}`;
}

/** The text around each left-out entry, to correct, leave out or pass. */
export function LeftOvers(props: {
  items: LeftOver[];
  busy: boolean;
  onChange: (section: LeftOver["sections"][number], change: object) => Promise<void>;
  onChecked: (item: LeftOver) => void;
}) {
  const { items, busy, onChange, onChecked } = props;
  if (!items.length) return null;
  return (
    <>
      <h2>Text to check ({items.length})</h2>
      <p>
        You left these entries out, but the text they came from is still used. Correct what is
        wrong, leave the section out, or mark it fine.
      </p>
      {items.map((item) => (
        <div className="group" key={item.fact_id}>
          <p>
            Left out: <strong>{say(item.left_out)}</strong> ({item.left_out.filename}
            {!item.approved && ", not approved yet"})
            {item.kept.map((kept) => (
              <span key={`${kept.document_id} ${kept.title}`} className="kept">
                You kept: <strong>{say(kept)}</strong> ({kept.filename})
              </span>
            ))}
          </p>
          <ul className="items">
            {item.sections.map((section, index) => (
              <EditableItem
                key={section.id}
                name={`section ${index + 1} of ${item.left_out.title}`}
                item={section}
                fields={CHUNK_FIELDS}
                onChange={(change) => onChange(section, change)}
              >
                <div className="muted">{section.context}</div>
                <div>{section.content}</div>
                {section.also.length > 0 && (
                  <div className="muted">
                    Unticking "Use this" also leaves out: {section.also.join(", ")}
                  </div>
                )}
              </EditableItem>
            ))}
          </ul>
          <button
            disabled={busy}
            aria-label={`The text about ${item.left_out.title} is fine`}
            onClick={() => onChecked(item)}
          >
            It's correct now
          </button>
        </div>
      ))}
    </>
  );
}
