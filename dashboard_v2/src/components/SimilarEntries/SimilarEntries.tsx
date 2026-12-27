import { useCallback, useEffect, useRef, useState } from "react";
import { changeItem } from "../../api/documents";
import { LeftOverText } from "./LeftOverText";
import { SimilarGroupCards } from "./SimilarGroupCards";
import {
  getLeftOvers,
  getSimilar,
  keepAll,
  type LeftOver,
  markChecked,
  type SimilarEntry,
  type SimilarGroup,
  combine,
  separate,
} from "../../api/similar";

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
  /** Open straight away, without waiting for the button. */
  openNow?: boolean;
  onOpened?: () => void;
}) {
  const { refreshKey, documentId, onChanged, onOpenChange } = props;
  const [open, setOpen] = useState(false);
  const [index, setIndex] = useState(0);
  const [groups, setGroups] = useState<SimilarGroup[]>([]);
  const [leftOvers, setLeftOvers] = useState<LeftOver[]>([]);
  const [leftOut, setLeftOut] = useState<SimilarEntry[]>([]);
  const [droppedSection, setDroppedSection] = useState<{ documentId: string; id: string } | null>(null);
  const [error, setError] = useState("");
  const [combined, setCombined] = useState<{ id: string; title: string } | null>(null);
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

  // Once there is something to show.
  const found = groups.length + leftOvers.length;
  useEffect(() => {
    if (!props.openNow || !found) return;
    setOpen(true);
    setIndex(0);
    onOpenChange?.(true);
    props.onOpened?.();
  }, [props.openNow, found]);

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
  const undoable = leftOut.length > 0 || !!droppedSection || !!combined;
  if (!shown.length && !texts.length && !undoable && !error) return null;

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
      {combined && (
        <p role="status">
          Combined into "{combined.title}".{" "}
          <button
            disabled={busy}
            onClick={() =>
              void act(async () => {
                await separate(combined.id);
                setCombined(null);
              })
            }
          >
            Undo
          </button>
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
        <SimilarGroupCards
          key={group.entries.map((e) => e.id).join()}
          group={group}
          busy={busy}
          onChange={change}
          onLeaveOut={(entries) => void act(() => leaveOut(entries))}
          onKeepAll={(ids) => void act(() => keepAll(ids))}
          onCombine={(combination) =>
            void act(async () => {
              const { fact_id } = await combine(combination);
              setCombined({ id: fact_id, title: combination.title });
            })
          }
        />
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
