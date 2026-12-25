import { useEffect, useRef, useState } from "react";
import type { AnswerSource } from "../hooks/useSSE";

interface Section {
  title: string;
  passages: { text: string; highlighted: boolean }[];
}

interface Props {
  source: AnswerSource;
  baseUrl: string;
  apiKey: string;
  sessionId: string;
  onClose: () => void;
}

/** Only web addresses are ever made clickable. */
export function webUrl(url: string | null): string | undefined {
  return url && /^https?:\/\//i.test(url) ? url : undefined;
}

/** The section of a document behind a source, with the cited part highlighted. */
export function SourcePopup({ source, baseUrl, apiKey, sessionId, onClose }: Props) {
  const [section, setSection] = useState<Section | null>(null);
  const [failed, setFailed] = useState(false);
  const closeRef = useRef<HTMLButtonElement>(null);
  const highlightRef = useRef<HTMLParagraphElement>(null);

  useEffect(() => {
    const abort = new AbortController();
    const params = new URLSearchParams({ session_id: sessionId, api_key: apiKey });
    fetch(`${baseUrl}/api/v1/chat/sources/${encodeURIComponent(source.id)}?${params}`, {
      signal: abort.signal,
    })
      .then((response) => {
        if (!response.ok) throw new Error(String(response.status));
        return response.json() as Promise<Section>;
      })
      .then(setSection)
      .catch(() => {
        if (!abort.signal.aborted) setFailed(true);
      });
    return () => abort.abort();
  }, [source.id, baseUrl, apiKey, sessionId]);

  useEffect(() => {
    closeRef.current?.focus();
  }, []);

  useEffect(() => {
    highlightRef.current?.scrollIntoView({ block: "nearest" });
  }, [section]);

  const url = webUrl(source.url);

  return (
    <div
      className="source-popup"
      role="dialog"
      aria-label={`Source ${source.label}`}
      onKeyDown={(e) => {
        if (e.key === "Escape") onClose();
      }}
    >
      <div className="source-card">
        <div className="source-card-header">
          <strong>
            [{source.label}] {section?.title ?? source.title}
          </strong>
          <button ref={closeRef} type="button" onClick={onClose} aria-label="Close source">
            ✕
          </button>
        </div>
        <div className="source-card-body">
          {failed && <p>This source isn't available any more.</p>}
          {!failed && !section && <p>Loading…</p>}
          {section?.passages.map((passage, i) => (
            <p
              key={i}
              ref={passage.highlighted ? highlightRef : undefined}
              className={passage.highlighted ? "source-passage highlighted" : "source-passage"}
            >
              {passage.text}
            </p>
          ))}
        </div>
        {url && (
          <a className="source-card-link" href={url} target="_blank" rel="noopener noreferrer">
            Open link ↗
          </a>
        )}
      </div>
    </div>
  );
}
