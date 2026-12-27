/**
 * ChatWidget — the main chat UI.
 *
 * Receives config from the web component (index.tsx) via props.
 * Handles four UI screens:
 *   1. "chat"         — normal conversation view
 *   2. "identity_gate"— collect name/email/company before continuing
 *   3. "rate_limit"   — daily limit hit, show Cal.com + email CTAs
 *
 * SSE flow:
 *   send() → EventSource opens → tokens arrive → messages[last].content grows
 *   → [DONE] received → streaming flag cleared
 *   → rate_limit / identity_gate event → switch screen
 */
import React, { useState, useRef, useCallback, useEffect } from "react";
import { BookingPrompt, isBookingDue } from "./components/BookingPrompt";
import { MessageList, type Message } from "./components/MessageList";
import { SourcePopup, webUrl } from "./components/SourcePopup";
import type { WidgetColors } from "./theme";
import { SuggestedQuestions } from "./components/SuggestedQuestions";
import { IdentityGateScreen } from "./components/IdentityGateScreen";
import { RateLimitScreen } from "./components/RateLimitScreen";
import { useSSE, type AnswerMetadata, type AnswerSource, type GatePayload } from "./hooks/useSSE";
import {
  getSessionId,
  newSessionId,
  getSavedEmail,
  getSavedName,
} from "./hooks/useSession";

export interface WidgetConfig {
  apiKey: string;
  baseUrl: string;
  greeting: string;
  suggestedQuestions: string[];
  themeColor: string;
  ownerName: string;
}

type Screen = "chat" | "identity_gate" | "rate_limit";

let msgCounter = 0;
function nextId() {
  return `m${++msgCounter}`;
}

/** A saved turn, as backend_v2 sends it. */
interface PastTurn {
  question: string;
  answer: string;
  metadata: AnswerMetadata | null;
  sources: AnswerSource[];
}

function toMessages({ question, answer, metadata, sources }: PastTurn): Message[] {
  return [
    { id: nextId(), role: "user", content: question },
    {
      id: nextId(),
      role: "assistant",
      content: answer,
      status: metadata?.status,
      evidence: metadata?.evidence,
      sources,
    },
  ];
}

export function ChatWidget({
  config,
  onColors,
}: {
  config: WidgetConfig;
  onColors: (colors: WidgetColors | null) => void;
}) {
  const [sessionId, setSessionId] = useState(getSessionId);

  // The server's name wins. The embed code's is for a backend without it.
  const [ownerName, setOwnerName] = useState(config.ownerName);
  const [bookingUrl, setBookingUrl] = useState("");
  const [avatar, setAvatar] = useState("");
  // They asked to meet, so the prompt shows now, whatever was skipped before.
  const [askedToBook, setAskedToBook] = useState(false);
  const greeting =
    config.greeting ||
    `Hi! I'm ${ownerName}'s career assistant. Ask me anything about their experience, skills, or projects.`;

  // --- UI state ---
  const [openSource, setOpenSource] = useState<AnswerSource | null>(null);
  const [isOpen, setIsOpen] = useState(false);
  // Asked again when the chat is opened, so saved changes show without a reload.
  useEffect(() => {
    fetch(`${config.baseUrl}/api/v1/chat/owner?api_key=${encodeURIComponent(config.apiKey)}`)
      .then((response) => (response.ok ? response.json() : null))
      .then((owner) => {
        if (!owner) return;
        if (owner.name) setOwnerName(owner.name);
        setBookingUrl(webUrl(owner.booking_url ?? null) ?? "");
        onColors(owner.colors ?? null);
        // Only a picture sent as data, so nothing is fetched from elsewhere.
        setAvatar(owner.avatar?.startsWith("data:image/") ? owner.avatar : "");
      })
      .catch(() => {});
  }, [config.baseUrl, config.apiKey, isOpen]);
  const [screen, setScreen] = useState<Screen>("chat");
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [gatePayload, setGatePayload] = useState<GatePayload | null>(null);
  // Visitor metadata collected at identity gate
  const [visitorEmail, setVisitorEmail] = useState(getSavedEmail());
  const [visitorName, setVisitorName] = useState(getSavedName());
  // Question that triggered the gate — re-sent after gate submission
  const pendingQuestionRef = useRef<string>("");

  const textareaRef = useRef<HTMLTextAreaElement>(null);

  // Whether suggested questions are still visible (hide after first user message)
  const showSuggestions = messages.length === 0;

  const [skippedAt, setSkippedAt] = useState(0);

  // Coming back to a conversation: fetched once, when the chat is first opened.
  const restored = useRef("");
  useEffect(() => {
    if (!isOpen || restored.current === sessionId) return;
    restored.current = sessionId;
    const query = new URLSearchParams({ session_id: sessionId, api_key: config.apiKey });
    fetch(`${config.baseUrl}/api/v1/chat/history?${query}`)
      .then((response) => (response.ok ? response.json() : []))
      .then((turns: PastTurn[]) => {
        // Before anything typed while this was on its way.
        setMessages((prev) => [...turns.flatMap(toMessages), ...prev]);
      })
      .catch(() => {});
  }, [config.baseUrl, config.apiKey, isOpen, sessionId]);

  /** The old messages are left behind with the old session ID. */
  function clearChat() {
    setSessionId(newSessionId());
    setMessages([]);
    setOpenSource(null);
    setAskedToBook(false);
    setSkippedAt(0);
  }

  // --- SSE hook ---
  const { state: sseState, send: sseSend } = useSSE({
    apiKey: config.apiKey,
    baseUrl: config.baseUrl,
    sessionId,
    onToken: (token) => {
      setMessages((prev) => {
        const last = prev[prev.length - 1];
        if (!last || last.role !== "assistant") return prev;
        return [
          ...prev.slice(0, -1),
          { ...last, content: last.content + token },
        ];
      });
    },
    onDone: () => {
      // Mark the last assistant message as no longer streaming
      setMessages((prev) => {
        const last = prev[prev.length - 1];
        if (!last || last.role !== "assistant") return prev;
        return [...prev.slice(0, -1), { ...last, streaming: false }];
      });
    },
    onGate: (payload) => {
      setGatePayload(payload);
      if (payload.reason === "rate_limit") {
        setScreen("rate_limit");
      } else {
        setScreen("identity_gate");
      }
    },
    onMetadata: (metadata: AnswerMetadata) => {
      setMessages((prev) => {
        const last = prev[prev.length - 1];
        if (!last || last.role !== "assistant") return prev;
        return [
          ...prev.slice(0, -1),
          {
            ...last,
            status: metadata.status,
            evidence: metadata.evidence,
            snapshotVersion: metadata.snapshot_version,
          },
        ];
      });
    },
    onBookingAsked: () => setAskedToBook(true),
    onSources: (sources) => {
      setMessages((prev) => {
        const last = prev[prev.length - 1];
        if (!last || last.role !== "assistant") return prev;
        return [...prev.slice(0, -1), { ...last, sources }];
      });
    },
    onError: (msg) => {
      setMessages((prev) => {
        const last = prev[prev.length - 1];
        if (last?.role === "assistant" && last.streaming) {
          return [
            ...prev.slice(0, -1),
            { ...last, content: msg, streaming: false },
          ];
        }
        return [
          ...prev,
          { id: nextId(), role: "assistant", content: msg, streaming: false },
        ];
      });
    },
  });

  const isStreaming = sseState === "streaming";

  // An error message has no status, so it doesn't count as an answer.
  const answers = messages.filter((m) => m.status && !m.streaming).length;
  const [booked, setBooked] = useState(false);
  const scheduled = !booked && isBookingDue(answers) && skippedAt !== answers;
  const offerBooking = !!bookingUrl && !isStreaming && (askedToBook || scheduled);

  /** Core send function — adds user bubble, creates empty assistant bubble, starts SSE */
  const sendQuestion = useCallback(
    (question: string, email?: string, name?: string) => {
      const q = question.trim();
      if (!q || isStreaming) return;
      setAskedToBook(false);

      // Add user message
      setMessages((prev) => [
        ...prev,
        { id: nextId(), role: "user", content: q },
        { id: nextId(), role: "assistant", content: "", streaming: true },
      ]);

      sseSend(q, (email ?? visitorEmail) || undefined, (name ?? visitorName) || undefined);
    },
    [isStreaming, sseSend, visitorEmail, visitorName]
  );

  /** Handle form submit from input area */
  function handleSend() {
    const q = input.trim();
    if (!q || isStreaming) return;
    setInput("");
    sendQuestion(q);
    // The send button takes the focus, and the box may have grown.
    textareaRef.current?.focus();
    if (textareaRef.current) textareaRef.current.style.height = "auto";
  }

  /** Auto-resize textarea as user types */
  function handleInputChange(e: React.ChangeEvent<HTMLTextAreaElement>) {
    setInput(e.target.value);
    const el = e.target;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 120)}px`;
  }

  /** Send on Enter (Shift+Enter = newline) */
  function handleKeyDown(e: React.KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  }

  /** Identity gate submitted — save details and re-send the pending question */
  function handleGateSubmit(name: string, email: string, _company: string) {
    setVisitorName(name);
    setVisitorEmail(email);
    setScreen("chat");
    const pending = pendingQuestionRef.current;
    pendingQuestionRef.current = "";
    if (pending) {
      // Small delay so screen switch renders first
      setTimeout(() => sendQuestion(pending, email, name), 50);
    }
  }

  // When user sends a question and we receive identity_gate, store the question
  // so we can re-send it after gate is cleared.
  useEffect(() => {
    if (screen === "identity_gate") {
      // The last user message is the one that triggered the gate
      const lastUser = [...messages].reverse().find((m) => m.role === "user");
      if (lastUser) {
        pendingQuestionRef.current = lastUser.content;
        // Remove the empty streaming assistant bubble (gate replaced it)
        setMessages((prev) => {
          const last = prev[prev.length - 1];
          if (last?.role === "assistant" && last.streaming) {
            return prev.slice(0, -1);
          }
          return prev;
        });
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [screen]);

  // Focus textarea when panel opens
  useEffect(() => {
    if (isOpen && screen === "chat") {
      textareaRef.current?.focus();
    }
  }, [isOpen, screen]);

  return (
    <>
      {/* ----- Floating bubble ----- */}
      <button
        className={isOpen ? "bubble" : "bubble bubble-waiting"}
        onClick={() => setIsOpen((o) => !o)}
        aria-label={isOpen ? "Close chat" : "Open chat"}
        type="button"
      >
        {isOpen ? "✕" : "💬"}
      </button>

      {/* ----- Chat panel ----- */}
      {isOpen && (
        <div className="panel" role="dialog" aria-label="Career assistant">
          {/* Header */}
          <div className="header">
            <div className="header-avatar">{avatar ? <img src={avatar} alt="" /> : "🤖"}</div>
            <div className="header-info">
              <div className="header-name">{ownerName}'s Assistant</div>
              <div className="header-status">
                {isStreaming ? "Typing…" : "Online"}
              </div>
            </div>
            <button
              className="header-close"
              onClick={() => setIsOpen(false)}
              aria-label="Close"
              type="button"
            >
              ✕
            </button>
          </div>

          {openSource && (
            <SourcePopup
              source={openSource}
              baseUrl={config.baseUrl}
              apiKey={config.apiKey}
              sessionId={sessionId}
              onClose={() => setOpenSource(null)}
            />
          )}

          {/* Screen routing */}
          {screen === "rate_limit" && gatePayload ? (
            <RateLimitScreen
              payload={gatePayload}
              onEmailSubmit={async (email) => {
                const res = await fetch(`${config.baseUrl}/api/v1/visitor/lead`, {
                  method: "POST",
                  headers: {
                    "Content-Type": "application/json",
                    "X-API-Key": config.apiKey,
                  },
                  body: JSON.stringify({ email, session_id: sessionId }),
                });
                if (!res.ok) throw new Error("Failed to submit");
              }}
            />
          ) : screen === "identity_gate" ? (
            <IdentityGateScreen
              questionsAnswered={messages.filter((m) => m.role === "user").length}
              onSubmit={handleGateSubmit}
              defaultEmail={visitorEmail}
              defaultName={visitorName}
            />
          ) : (
            <>
              {/* Messages */}
              <MessageList
                messages={messages}
                greeting={greeting}
                onOpenSource={setOpenSource}
                onClear={isStreaming ? undefined : clearChat}
              />

              {/* Suggested questions (hidden after first message) */}
              {showSuggestions && (
                <SuggestedQuestions
                  questions={config.suggestedQuestions}
                  onSelect={(q) => sendQuestion(q)}
                />
              )}

              {offerBooking && (
                <BookingPrompt
                  url={bookingUrl}
                  onBook={() => {
                    setBooked(true);
                    setAskedToBook(false);
                  }}
                  onSkip={() => {
                    setSkippedAt(answers);
                    setAskedToBook(false);
                  }}
                />
              )}

              {/* Input */}
              <div className="input-area">
                <textarea
                  ref={textareaRef}
                  className="input-textarea"
                  rows={1}
                  placeholder="Ask about experience, skills, projects…"
                  value={input}
                  onChange={handleInputChange}
                  onKeyDown={handleKeyDown}
                />
                <button
                  className="send-btn"
                  onClick={handleSend}
                  disabled={isStreaming || !input.trim()}
                  aria-label="Send"
                  type="button"
                >
                  ➤
                </button>
              </div>
            </>
          )}
        </div>
      )}
    </>
  );
}
