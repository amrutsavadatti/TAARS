import { useCallback, useEffect, useState } from "react";
import { approveDocument, changeItem, type Detail, getDocument, type Kind } from "../../api/documents";
import { EditableItem, type FieldSpec } from "../EditableItem/EditableItem";
import { CHUNK_FIELDS, FACT_FIELDS } from "../EditableItem/fields";
import { SimilarEntries } from "../SimilarEntries/SimilarEntries";
import { Pager } from "../Pager/Pager";
import { Tabs } from "../Tabs/Tabs";
import { usePager } from "../Pager/usePager";

const LINK_FIELDS: FieldSpec[] = [{ name: "url", label: "Web address" }];

export function ReviewScreen({ id, onBack }: { id: string; onBack: () => void }) {
  const [detail, setDetail] = useState<Detail | null>(null);
  const [error, setError] = useState("");
  const [approving, setApproving] = useState(false);
  const [tab, setTab] = useState<Kind>("facts");
  const [settling, setSettling] = useState(false);
  const factPages = usePager(detail?.facts.length ?? 0, 4);
  const chunkPages = usePager(detail?.chunks.length ?? 0, 1);
  const linkPages = usePager(detail?.links.length ?? 0, 6);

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
          <button className="primary" disabled={approving} onClick={() => void approve()}>
            {approving ? "Approving…" : "Approve"}
          </button>
        </p>
      )}
      {error && <p role="alert">{error}</p>}
      {detail.removed.length > 0 && (
        <details className="removed">
          <summary>Private details were removed ({detail.removed.length})</summary>
          <p className="muted">
            Your pay, age, health and marital status are never stored or shown to visitors. Your
            file is unchanged. If something else was taken out, type it back into its section.
          </p>
          <ul>
            {detail.removed.map(({ category, place }, index) => (
              <li key={index}>
                {category} under “{place}”
              </li>
            ))}
          </ul>
        </details>
      )}
      <SimilarEntries
        documentId={id}
        refreshKey={JSON.stringify([detail.approved_at, detail.facts, detail.chunks])}
        onChanged={() => void load()}
        onOpenChange={setSettling}
      />

      <div hidden={settling}>
        <Tabs
          label="What was found"
          current={tab}
          onChange={setTab}
          tabs={[
            { id: "facts", name: `Facts (${detail.facts.length})` },
            { id: "chunks", name: `Text sections (${detail.chunks.length})` },
            { id: "links", name: `Links (${detail.links.length})` },
          ]}
        />
        <p className="muted">
          Text sections and facts are kept separately. If a mistake shows in both, correct both.
        </p>
        <div hidden={tab !== "facts"}>
      <ul className="items">
        {detail.facts.map((fact, index) => (
          <EditableItem
            hidden={factPages.hidden(index)}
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
          <Pager pager={factPages} />
        </div>
        <div hidden={tab !== "chunks"}>
      <ul className="items">
        {detail.chunks.map((chunk, index) => (
          <EditableItem
            hidden={chunkPages.hidden(index)}
            key={chunk.id}
            name={`section ${index + 1}`}
            item={chunk}
            fields={CHUNK_FIELDS}
            onChange={(values) => change("chunks", chunk.id, values)}
          >
            <div className="muted">{chunk.context}</div>
            {chunk.flags.length > 0 && (
              <p className="flag">
                Contains a {chunk.flags.join(" and a ")}. Visitors may be told it, so leave this
                section out if you don’t want that.
              </p>
            )}
            {chunk.content}
          </EditableItem>
        ))}
      </ul>
          <Pager pager={chunkPages} />
        </div>
        <div hidden={tab !== "links"}>
      <ul className="items">
        {detail.links.map((link, index) => (
          <EditableItem
            hidden={linkPages.hidden(index)}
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
          <Pager pager={linkPages} />
        </div>
      </div>
    </>
  );
}
