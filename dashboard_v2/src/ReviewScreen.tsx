import { useCallback, useEffect, useState } from "react";
import { approveDocument, changeItem, type Detail, getDocument, type Kind } from "./documentsApi";
import { EditableItem, type FieldSpec } from "./EditableItem";

const CHUNK_FIELDS: FieldSpec[] = [{ name: "content", label: "Text", type: "textarea" }];
const FACT_FIELDS: FieldSpec[] = [
  { name: "title", label: "Title" },
  { name: "organization", label: "Organization", clearable: true },
  { name: "start_date", label: "Start (YYYY-MM)", type: "date", clearable: true },
  { name: "end_date", label: "End (YYYY-MM)", type: "date", clearable: true },
  { name: "is_current", label: "Still ongoing", type: "checkbox" },
  { name: "skills", label: "Skills, separated by commas", type: "list" },
  { name: "summary", label: "Summary", type: "textarea", clearable: true },
];
const LINK_FIELDS: FieldSpec[] = [{ name: "url", label: "Web address" }];

export function ReviewScreen({ id, onBack }: { id: string; onBack: () => void }) {
  const [detail, setDetail] = useState<Detail | null>(null);
  const [error, setError] = useState("");
  const [approving, setApproving] = useState(false);

  const load = useCallback(async () => {
    setError("");
    try {
      setDetail(await getDocument(id));
    } catch (failure) {
      setError((failure as Error).message);
    }
  }, [id]);

  useEffect(() => void load(), [load]);

  const back = <button onClick={onBack}>Back to documents</button>;
  if (!detail) {
    return (
      <>
        {back}
        {error ? (
          <p role="alert">
            {error} <button onClick={() => void load()}>Try again</button>
          </p>
        ) : (
          <p>Loading…</p>
        )}
      </>
    );
  }

  async function change(kind: Kind, itemId: string, values: object) {
    const saved = await changeItem<{ id: string }>(id, kind, itemId, values);
    setDetail((now) => ({
      ...now!,
      [kind]: now![kind].map((item) => (item.id === itemId ? saved : item)),
    }));
  }

  async function approve() {
    setError("");
    setApproving(true);
    try {
      setDetail(await approveDocument(id));
    } catch (failure) {
      setError((failure as Error).message);
    } finally {
      setApproving(false);
    }
  }

  return (
    <>
      {back}
      <h1>{detail.filename}</h1>
      {detail.approved_at ? (
        <p role="status">Approved. Your assistant is using this, and changes take effect at once.</p>
      ) : (
        <p>
          Nothing here is used until you approve it.{" "}
          <button disabled={approving} onClick={() => void approve()}>
            {approving ? "Approving…" : "Approve"}
          </button>
        </p>
      )}
      {error && <p role="alert">{error}</p>}
      <p className="muted">
        Text sections and facts are kept separately. If a mistake shows in both, correct both.
      </p>

      <h2>Text sections ({detail.chunks.length})</h2>
      <ul className="items">
        {detail.chunks.map((chunk, index) => (
          <EditableItem
            key={chunk.id}
            name={`section ${index + 1}`}
            item={chunk}
            fields={CHUNK_FIELDS}
            onChange={(values) => change("chunks", chunk.id, values)}
          >
            <div className="muted">{chunk.context}</div>
            {chunk.content}
          </EditableItem>
        ))}
      </ul>

      <h2>Facts ({detail.facts.length})</h2>
      <ul className="items">
        {detail.facts.map((fact) => (
          <EditableItem
            key={fact.id}
            name={fact.title}
            item={fact}
            fields={FACT_FIELDS}
            onChange={(values) => change("facts", fact.id, values)}
          >
            <strong>{fact.title}</strong>
            {fact.organization && ` at ${fact.organization}`}
            <div className="muted">
              {[
                fact.kind,
                (fact.start_date || fact.end_date || fact.is_current) &&
                  `${fact.start_date ?? "?"} to ${fact.is_current ? "now" : (fact.end_date ?? "?")}`,
                fact.skills.join(", "),
              ]
                .filter(Boolean)
                .join(" · ")}
            </div>
            {fact.summary}
          </EditableItem>
        ))}
      </ul>

      <h2>Links ({detail.links.length})</h2>
      <ul className="items">
        {detail.links.map((link) => (
          <EditableItem
            key={link.id}
            name={`link ${link.url}`}
            item={link}
            fields={LINK_FIELDS}
            onChange={(values) => change("links", link.id, values)}
          >
            <strong>{link.text}</strong> {link.url}
          </EditableItem>
        ))}
      </ul>
    </>
  );
}
