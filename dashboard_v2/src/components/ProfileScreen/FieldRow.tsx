import type { Field } from "../../api/profile";

/** One answer and its Share switch. */
export function FieldRow(props: {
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
        <textarea rows={2} {...input} />
      ) : (
        <input inputMode={field.kind === "email" ? "email" : "text"} {...input} />
      )}
      {field.key === "name" ? (
        <span className="muted">Always shown</span>
      ) : (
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
      )}
    </div>
  );
}
