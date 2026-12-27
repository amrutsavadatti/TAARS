import { useCallback, useEffect, useState } from "react";
import { approveDocument, changeItem, type Detail, getDocument, type Kind } from "../../api/documents";
import { SimilarEntries } from "../SimilarEntries/SimilarEntries";
import { Tabs } from "../Tabs/Tabs";
import { FactList } from "./FactList";
import { LinkList } from "./LinkList";
import { RemovedDetails } from "./RemovedDetails";
import { SectionList } from "./SectionList";

export function ReviewScreen({ id, onBack }: { id: string; onBack: () => void }) {
  const [detail, setDetail] = useState<Detail | null>(null);
  const [error, setError] = useState("");
  const [approving, setApproving] = useState(false);
  const [tab, setTab] = useState<Kind>("facts");
  const [settling, setSettling] = useState(false);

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
      <RemovedDetails removed={detail.removed} />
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
          <FactList facts={detail.facts} onChange={(item, values) => change("facts", item, values)} />
        </div>
        <div hidden={tab !== "chunks"}>
          <SectionList
            chunks={detail.chunks}
            onChange={(item, values) => change("chunks", item, values)}
          />
        </div>
        <div hidden={tab !== "links"}>
          <LinkList links={detail.links} onChange={(item, values) => change("links", item, values)} />
        </div>
      </div>
    </>
  );
}
