import { type ChangeEvent, useCallback, useEffect, useRef, useState } from "react";
import {
  deleteDocument,
  type Document,
  listDocuments,
  processDocuments,
  uploadDocument,
} from "../../api/documents";
import type { Destination } from "../HomeScreen/HomeScreen";
import { ReviewScreen } from "../ReviewScreen/ReviewScreen";
import { SimilarEntries } from "../SimilarEntries/SimilarEntries";

// The API also takes Markdown and text. The app offers those later (PRD section 14).
const ACCEPTED = [".pdf", ".docx"];

function stage(document: Document, started: boolean): string {
  if (document.status === "queued") {
    return started ? "Waiting to start…" : "Uploaded. Press Process to read it.";
  }
  if (document.status === "running") return "Reading and indexing…";
  if (document.status === "failed") return `Failed: ${document.error ?? "unknown reason"}`;
  return document.approved_at ? "Approved" : "Ready to review";
}

const isPending = (d: Document) => d.status === "queued" || d.status === "running";

export function DocumentsScreen(props: {
  pollMs?: number;
  /** A file to review, or the similar entries to settle, asked for from elsewhere. */
  destination?: Destination | null;
  onArrived?: () => void;
}) {
  const { pollMs = 2000, destination, onArrived } = props;
  const [documents, setDocuments] = useState<Document[] | null>(null);
  const [listError, setListError] = useState("");
  const [uploading, setUploading] = useState("");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [confirming, setConfirming] = useState("");
  const [reviewing, setReviewing] = useState("");
  const [settling, setSettling] = useState(false);
  const [wantsSettle, setWantsSettle] = useState(false);
  const [started, setStarted] = useState(false); // Process was pressed, and isn't finished
  const latest = useRef(0);

  const refresh = useCallback(async () => {
    const mine = ++latest.current;
    try {
      const found = await listDocuments();
      // A slower, older reply must not bring back something since deleted.
      if (mine !== latest.current) return;
      setDocuments(found);
      setListError("");
    } catch (failure) {
      if (mine === latest.current) setListError((failure as Error).message);
    }
  }, []);

  useEffect(() => void refresh(), [refresh]);

  useEffect(() => {
    if (destination?.to !== "review" && destination?.to !== "settle") return;
    setReviewing(destination.to === "review" ? destination.id : "");
    setWantsSettle(destination.to === "settle");
    setSettling(false);
    onArrived?.();
  }, [destination, onArrived]);

  // Ask again only while files are being read: a file that is just waiting would
  // keep the server busy for nothing. Each reply, or failure, sets state, which
  // schedules the next one.
  useEffect(() => {
    const pending = documents?.some(isPending);
    if (started && documents && !pending) setStarted(false);
    if (!documents?.some((d) => d.status === "running") && !(started && pending)) return;
    const timer = setTimeout(() => void refresh(), pollMs);
    return () => clearTimeout(timer);
  }, [documents, listError, pollMs, refresh, started]);

  async function upload(event: ChangeEvent<HTMLInputElement>, replaces?: string) {
    const input = event.target;
    const file = input.files?.[0];
    input.value = ""; // so that choosing the same file again is noticed
    if (!file) return;
    setError("");
    setNotice("");
    if (!ACCEPTED.some((ending) => file.name.toLowerCase().endsWith(ending))) {
      setError("Choose a PDF or Word (.docx) file.");
      return;
    }
    setUploading(file.name);
    try {
      const result = await uploadDocument(file, replaces);
      if (result.duplicate) setNotice(`You already uploaded this file, as ${result.filename}.`);
    } catch (failure) {
      setError((failure as Error).message);
    } finally {
      setUploading("");
    }
    await refresh();
  }

  async function process() {
    setError("");
    setNotice("");
    try {
      await processDocuments();
      setStarted(true);
    } catch (failure) {
      setError((failure as Error).message);
    }
    await refresh();
  }

  async function remove(id: string) {
    setError("");
    setNotice("");
    setConfirming("");
    try {
      await deleteDocument(id);
    } catch (failure) {
      setError((failure as Error).message);
    }
    await refresh();
  }

  if (reviewing) {
    return (
      <ReviewScreen
        key={reviewing}
        id={reviewing}
        onBack={() => {
          setReviewing("");
          void refresh(); // approving changes the list
        }}
      />
    );
  }

  const beingReplaced = new Set(documents?.map((d) => d.replaces_id));

  return (
    <>
      <h1>Your documents</h1>
      {documents && documents.length > 0 && (
        <SimilarEntries
          refreshKey={documents.map((d) => `${d.id} ${d.status} ${d.approved_at}`).join()}
          onOpenChange={setSettling}
          openNow={wantsSettle}
          onOpened={() => setWantsSettle(false)}
        />
      )}
      <div hidden={settling}>
        <label>
          Upload a PDF or Word file (up to 10 MB)
          <input
            type="file"
            accept={ACCEPTED.join(",")}
            disabled={!!uploading}
            onChange={(event) => void upload(event)}
          />
        </label>
        {uploading && <p role="status">Uploading {uploading}…</p>}
        {notice && <p role="status">{notice}</p>}
        {error && <p role="alert">{error}</p>}
        {listError && (
          <p role="alert">
            {listError} <button onClick={() => void refresh()}>Try again</button>
          </p>
        )}

        {!started && documents?.some(isPending) && (
          <button className="primary" onClick={() => void process()}>
            Process uploads
          </button>
        )}

        {!documents && !listError && <p>Loading…</p>}
        {documents?.length === 0 && <p>Nothing uploaded yet.</p>}
      </div>
      <ul className="documents" hidden={settling}>
        {documents?.map((document) => (
          <li key={document.id}>
            <div>
              <strong>{document.filename}</strong>
              {document.version > 1 && ` (version ${document.version})`}
              <div>{stage(document, started)}</div>
              {document.replaces_id && (
                <div>A new version. The old one stays live until you approve this.</div>
              )}
            </div>
            <div className="actions">
              {document.status === "done" && (
                <button
                  aria-label={`Review ${document.filename}`}
                  onClick={() => setReviewing(document.id)}
                >
                  {document.approved_at ? "View and edit" : "Review"}
                </button>
              )}
              {document.approved_at && !beingReplaced.has(document.id) && (
                <label className="replace">
                  Upload a new version
                  <input
                    type="file"
                    aria-label={`New version of ${document.filename}`}
                    accept={ACCEPTED.join(",")}
                    disabled={!!uploading}
                    onChange={(event) => void upload(event, document.id)}
                  />
                </label>
              )}
              {confirming === document.id ? (
                <div className="confirm">
                  <span>Delete it and everything taken from it?</span>
                  <button className="danger" onClick={() => void remove(document.id)}>
                    Yes, delete
                  </button>
                  <button onClick={() => setConfirming("")}>Keep</button>
                </div>
              ) : (
                <button
                  aria-label={`Delete ${document.filename}`}
                  onClick={() => setConfirming(document.id)}
                >
                  Delete
                </button>
              )}
            </div>
          </li>
        ))}
      </ul>
    </>
  );
}
