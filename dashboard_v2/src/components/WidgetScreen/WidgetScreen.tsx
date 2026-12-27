import { useState } from "react";
import { request } from "../../api/client";
import { WIDGET_SCRIPT } from "../ChatPreview/ChatPreview";
import { BookingLink } from "./BookingLink";
import { WidgetAvatar } from "./WidgetAvatar";
import { WidgetColors } from "./WidgetColors";

// No name here: the widget asks the server, so it can't go out of date.
export function embedCode(key: string, origin = window.location.origin) {
  return `<script
  src="${origin}${WIDGET_SCRIPT}"
  data-api-key="${key}"
  data-base-url="${origin}"
  async
></script>`;
}

export function WidgetScreen() {
  const [confirming, setConfirming] = useState(false);
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [copied, setCopied] = useState(false);

  async function makeKey() {
    setConfirming(false);
    setError("");
    setBusy(true);
    try {
      const { chat_key } = await request<{ chat_key: string }>("POST", "/chat-key");
      setCode(embedCode(chat_key));
      setCopied(false);
    } catch (failure) {
      setError((failure as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function copy() {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
    } catch {
      setError("Couldn't copy it. Select the code and copy it yourself.");
    }
  }

  return (
    <>
      <h1>Add the chat to your site</h1>
      <p>
        Paste the embed code into your page, just before <code>&lt;/body&gt;</code>. It holds your
        chat key, which anyone viewing your page can see. It only lets them ask questions.
      </p>
      <p>The code is shown once, because the key isn't stored.</p>

      {confirming ? (
        <div className="confirm">
          <span>Your current chat key stops working. A site using it stops answering until updated.</span>
          <button className="danger" onClick={() => void makeKey()}>Yes, make a new key</button>
          <button onClick={() => setConfirming(false)}>Keep the current one</button>
        </div>
      ) : (
        <button className="primary" disabled={busy} onClick={() => setConfirming(true)}>
          Make a new key and show the code
        </button>
      )}
      {error && <p role="alert">{error}</p>}
      {code && (
        <>
          <pre className="code">{code}</pre>
          <button onClick={() => void copy()}>Copy</button>
          {copied && <span role="status"> Copied.</span>}
        </>
      )}
      <p className="muted">
        This address only works while the app runs on your computer. It changes once TAARS is hosted.
      </p>
      <BookingLink />
      <WidgetColors />
      <WidgetAvatar />
    </>
  );
}
