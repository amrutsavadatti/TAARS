import React, { useEffect, useRef } from "react";
import type { AnswerEvidence, AnswerSource } from "../hooks/useSSE";
import { webUrl } from "./SourcePopup";

export interface Message {
  id: string;
  role: "user" | "assistant";
  /** Complete text for user messages; partial accumulation for assistant during streaming */
  content: string;
  /** True while the assistant is still streaming this message */
  streaming?: boolean;
  status?: "SUPPORTED" | "PARTIAL" | "UNANSWERABLE";
  evidence?: AnswerEvidence[];
  sources?: AnswerSource[];
  snapshotVersion?: number;
}

interface Props {
  messages: Message[];
  greeting: string;
  onOpenSource: (source: AnswerSource) => void;
  /** Not given while an answer is arriving */
  onClear?: () => void;
}

const ADDRESS = /(https?:\/\/[^\s<>"']+)/;

/** The text with its web addresses made clickable. */
function withLinks(text: string) {
  // Splitting on a captured group leaves the addresses at the odd positions.
  return text.split(ADDRESS).map((part, index) => {
    const address = index % 2 ? part.replace(/[.,;:!?)\]]+$/, "") : "";
    const url = address && webUrl(address);
    if (!url) return part;
    return (
      <React.Fragment key={index}>
        <a href={url} target="_blank" rel="noopener noreferrer">
          {address}
        </a>
        {part.slice(address.length)}
      </React.Fragment>
    );
  });
}

/** A source's title: opens its section, or its address if it is only a link. */
function SourceTitle({
  evidence,
  source,
  onOpen,
}: {
  evidence: AnswerEvidence;
  source: AnswerSource | undefined;
  onOpen: (source: AnswerSource) => void;
}) {
  if (!source) return <strong>{evidence.title}</strong>;
  if (source.type !== "link") {
    return (
      <button type="button" className="source-open" onClick={() => onOpen(source)}>
        {evidence.title}
      </button>
    );
  }
  const url = webUrl(source.url);
  if (!url) return <strong>{evidence.title}</strong>;
  return (
    <a className="source-open" href={url} target="_blank" rel="noopener noreferrer">
      {evidence.title} ↗
    </a>
  );
}

/** Typing indicator shown while assistant is streaming a new message */
function TypingIndicator() {
  return (
    <div className="message-row assistant">
      <div className="typing-indicator">
        <span className="typing-dot" />
        <span className="typing-dot" />
        <span className="typing-dot" />
      </div>
    </div>
  );
}

export function MessageList({ messages, greeting, onOpenSource, onClear }: Props) {
  const bottomRef = useRef<HTMLDivElement>(null);

  // Auto-scroll to bottom whenever messages change
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  // Are we currently streaming (last message is assistant + streaming)?
  const lastMsg = messages[messages.length - 1];
  const isStreaming =
    lastMsg?.role === "assistant" && lastMsg.streaming === true;

  return (
    <div className="messages">
      {/* Greeting */}
      <p className="message-greeting">{greeting}</p>

      {messages.map((msg) => (
        <div key={msg.id} className={`message-row ${msg.role}`}>
          <div className="message-bubble">
            {/* Only backend_v2 sends sources, and it lets through only approved links. */}
            {msg.role === "assistant" && msg.sources ? withLinks(msg.content) : msg.content}
            {/* Blinking cursor while streaming */}
            {msg.streaming && <span style={{ opacity: 0.6 }}>▌</span>}
            {msg.role === "assistant" && !msg.streaming && msg.status && (
              <div className="answer-grounding">
                <span className={`answer-status ${msg.status.toLowerCase()}`}>
                  {msg.status === "SUPPORTED"
                    ? "Grounded"
                    : msg.status === "PARTIAL"
                      ? "Partially grounded"
                      : "No profile evidence"}
                </span>
                {msg.evidence && msg.evidence.length > 0 && (
                  <details className="answer-evidence">
                    <summary>
                      {msg.evidence.length} {msg.evidence.length === 1 ? "source" : "sources"}
                    </summary>
                    <div className="evidence-list">
                      {msg.evidence.map((evidence) => (
                        <div className="evidence-item" key={`${evidence.source_type}:${evidence.source_id}`}>
                          {!msg.sources && (
                            <span className="evidence-type">
                              {evidence.source_type.replace("_", " ")}
                            </span>
                          )}
                          <SourceTitle
                            evidence={evidence}
                            source={msg.sources?.find((s) => s.id === evidence.source_id)}
                            onOpen={onOpenSource}
                          />
                          {evidence.quote && <p>{evidence.quote}</p>}
                        </div>
                      ))}
                    </div>
                  </details>
                )}
              </div>
            )}
          </div>
        </div>
      ))}

      {/* Show typing dots only if assistant hasn't started content yet */}
      {isStreaming && lastMsg.content === "" && <TypingIndicator />}

      {onClear && messages.length > 0 && (
        <button type="button" className="clear-chat" onClick={onClear}>
          Clear chat
        </button>
      )}

      <div ref={bottomRef} />
    </div>
  );
}
