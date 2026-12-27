import { EditableItem } from "../EditableItem/EditableItem";
import { CHUNK_FIELDS } from "../EditableItem/fields";
import type { LeftOver, Wording } from "../../api/similar";

function say(w: Wording) {
  const end = w.is_current ? "now" : (w.end_date ?? "?");
  const dates = w.start_date || w.end_date || w.is_current ? `, ${w.start_date ?? "?"} to ${end}` : "";
  return `${w.title}${w.organization ? ` at ${w.organization}` : ""}${dates}`;
}

/** The text around one left-out entry, to correct, leave out or pass. */
export function LeftOverText(props: {
  item: LeftOver;
  busy: boolean;
  onChange: (section: LeftOver["sections"][number], change: object) => Promise<void>;
  onChecked: (item: LeftOver) => void;
}) {
  const { item, busy, onChange, onChecked } = props;
  return (
    <div>
      <h2>Text to check</h2>
      <p>This was read from an entry you left out or changed, and the text is still used.</p>
      <p>
        Was: <strong>{say(item.left_out)}</strong> ({item.left_out.filename}
        {!item.approved && ", not approved yet"})
        {item.kept.map((kept) => (
          <span key={`${kept.document_id} ${kept.title}`} className="kept">
            Now: <strong>{say(kept)}</strong> ({kept.filename})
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
  );
}
