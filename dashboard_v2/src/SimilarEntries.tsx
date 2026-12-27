import { useCallback, useEffect, useRef, useState } from "react";
import { changeItem } from "./documentsApi";
import { EditableItem } from "./EditableItem";
import { FACT_FIELDS } from "./fields";
import { LeftOvers } from "./LeftOvers";
import {
  getLeftOvers,
  getSimilar,
  keepAll,
  type LeftOver,
  markChecked,
  type SimilarEntry,
  type SimilarGroup,
} from "./similarApi";

const use = (entry: SimilarEntry, change: object) =>
  changeItem(entry.document_id, "facts", entry.id, change);

/**
 * Entries from different documents that seem to be the same thing.
 * `refreshKey` changes when the documents do. With `documentId`, only the
 * groups that document is part of are shown.
 */
export function SimilarEntries(props: {
  refreshKey: string;
  documentId?: string;
  onChanged?: () => void;
}) {
  const { refreshKey, documentId, onChanged } = props;
  const [groups, setGroups] = useState<SimilarGroup[]>([]);
  const [leftOvers, setLeftOvers] = useState<LeftOver[]>([]);
  const [leftOut, setLeftOut] = useState<SimilarEntry[]>([]);
  const [droppedSection, setDroppedSection] = useState<{ documentId: string; id: string } | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const latest = useRef(0);

  const load = useCallback(async () => {
    const mine = ++latest.current;
    try {
      const [found, texts] = await Promise.all([getSimilar(), getLeftOvers()]);
      if (mine !== latest.current) return;
      setGroups(found);
      setLeftOvers(texts);
      setError("");
    } catch (failure) {
      if (mine === latest.current) setError(`Couldn't look for similar entries. ${(failure as Error).message}`);
    }
  }, []);

  useEffect(() => void load(), [load, refreshKey]);

  async function changed() {
    await load();
    onChanged?.();
  }

  async function act(work: () => Promise<void>) {
    setBusy(true);
    let problem = "";
    try {
      await work();
    } catch (failure) {
      problem = (failure as Error).message;
    }
    await changed();
    if (problem) setError(problem);
    setBusy(false);
  }

  /** Switches these off, remembering the ones that were, so they can be brought back. */
  async function leaveOut(entries: SimilarEntry[]) {
    setLeftOut([]);
    for (const entry of entries) {
      await use(entry, { excluded: true });
      setLeftOut((done) => [...done, entry]);
    }
  }

  async function bringBack() {
    for (const entry of leftOut) await use(entry, { excluded: false });
    setLeftOut([]);
  }

  /** The switch and the edit form of one entry. */
  async function change(entry: SimilarEntry, values: object) {
    await use(entry, values);
    if ("excluded" in values) setLeftOut([entry]);
    await changed();
  }

  /** Corrects a text section, or leaves it out. */
  async function changeSection(section: LeftOver["sections"][number], values: object) {
    await changeItem(section.document_id, "chunks", section.id, values);
    if ("excluded" in values) setDroppedSection({ documentId: section.document_id, id: section.id });
    await changed();
  }

  async function bringSectionBack() {
    await changeItem(droppedSection!.documentId, "chunks", droppedSection!.id, { excluded: false });
    setDroppedSection(null);
  }

  const texts = documentId
    ? leftOvers.filter((item) =>
        [item.left_out, ...item.kept].some((w) => w.document_id === documentId),
      )
    : leftOvers;
  const shown = documentId
    ? groups.filter((group) => group.entries.some((e) => e.document_id === documentId))
    : groups;
  if (!shown.length && !texts.length && !leftOut.length && !droppedSection && !error) return null;

  return (
    <section className="similar">
      {(shown.length > 0 || leftOut.length > 0) && <h2>Similar entries ({shown.length})</h2>}
      {shown.length > 0 && (
        <p>
          These look like the same thing in different documents. Keep one, correct it, or keep
          them all. What differs is <mark>marked</mark>.
        </p>
      )}
      {error && <p role="alert">{error}</p>}
      {leftOut.length > 0 && (
        <p role="status">
          Left out {leftOut.map((e) => `"${e.title}" from ${e.filename}`).join(", ")}.{" "}
          <button disabled={busy} onClick={() => void act(bringBack)}>Undo</button>{" "}
          You can also switch an entry back on later, under View and edit.
        </p>
      )}
      {shown.map((group) => (
        <div className="group" key={group.entries.map((e) => e.id).join()}>
          <ul className="items">
            {group.entries.map((entry) => {
              const part = (field: string, text: string) =>
                group.differs.includes(field) ? <mark>{text}</mark> : text;
              return (
                <EditableItem
                  key={entry.id}
                  name={`${entry.title} from ${entry.filename}`}
                  item={entry}
                  fields={FACT_FIELDS}
                  onChange={(values) => change(entry, values)}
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
                    onClick={() => void act(() => leaveOut(group.entries.filter((e) => e !== entry)))}
                  >
                    Keep only this one
                  </button>
                </EditableItem>
              );
            })}
          </ul>
          <button
            disabled={busy}
            onClick={() => void act(() => keepAll(group.entries.map((e) => e.id)))}
          >
            Keep {group.entries.length === 2 ? "both" : "all"}, they're different
          </button>
        </div>
      ))}
      {droppedSection && (
        <p role="status">
          Left out a text section.{" "}
          <button disabled={busy} onClick={() => void act(bringSectionBack)}>Put it back</button>
        </p>
      )}
      <LeftOvers
        items={texts}
        busy={busy}
        onChange={changeSection}
        onChecked={(item) => void act(() => markChecked(item.fact_id))}
      />
    </section>
  );
}
