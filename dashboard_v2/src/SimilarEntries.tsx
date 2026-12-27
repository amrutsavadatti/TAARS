import { useCallback, useEffect, useRef, useState } from "react";
import { changeItem } from "./documentsApi";
import { EditableItem } from "./EditableItem";
import { FACT_FIELDS } from "./fields";
import { LeftOverText } from "./LeftOvers";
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
  /** Told when this takes over the screen, so the rest can step aside. */
  onOpenChange?: (open: boolean) => void;
}) {
  const { refreshKey, documentId, onChanged, onOpenChange } = props;
  const [open, setOpen] = useState(false);
  const [index, setIndex] = useState(0);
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

  function show(next: boolean) {
    setOpen(next);
    setIndex(0);
    onOpenChange?.(next);
  }

  const total = shown.length + texts.length;
  const at = Math.min(index, Math.max(total - 1, 0));
  const group: SimilarGroup | undefined = shown[at];
  const text = group ? undefined : texts[at - shown.length];

  if (!open) {
    const count = (n: number, one: string, many: string) => (n ? `${n} ${n === 1 ? one : many}` : "");
    const found = [
      count(shown.length, "set of similar entries", "sets of similar entries"),
      count(texts.length, "text section to check", "text sections to check"),
    ].filter(Boolean);
    return (
      <div className="banner">
        <span>{error || found.join(" and ") || "All settled."}</span>
        <button className="primary" onClick={() => show(true)}>Settle them</button>
      </div>
    );
  }

  return (
    <section className="similar">
      <div className="bar">
        <button onClick={() => show(false)}>Done for now</button>
        {total > 0 && <span className="muted">{at + 1} of {total}</span>}
      </div>
      {error && <p role="alert">{error}</p>}
      {leftOut.length > 0 && (
        <p role="status">
          Left out {leftOut.map((e) => `"${e.title}" from ${e.filename}`).join(", ")}.{" "}
          <button disabled={busy} onClick={() => void act(bringBack)}>Undo</button>
        </p>
      )}
      {droppedSection && (
        <p role="status">
          Left out a text section.{" "}
          <button disabled={busy} onClick={() => void act(bringSectionBack)}>Put it back</button>
        </p>
      )}
      {total === 0 && <p>All settled.</p>}

      {group && (
        <div key={group.entries.map((e) => e.id).join()}>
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
      )}
      {text && (
        <LeftOverText
          key={text.fact_id}
          item={text}
          busy={busy}
          onChange={changeSection}
          onChecked={(item) => void act(() => markChecked(item.fact_id))}
        />
      )}

      {total > 1 && (
        <div className="pager">
          <button disabled={at === 0} onClick={() => setIndex(at - 1)}>Back</button>
          <button disabled={at === total - 1} onClick={() => setIndex(at + 1)}>Skip</button>
        </div>
      )}
    </section>
  );
}
