import { useEffect } from "react";

// Built from the widget's own source, so it is the same one a website loads.
export const WIDGET_SCRIPT = "/widget/widget.iife.js";
const WIDGET_TAG = "career-assistant-widget";

/** The real chat widget in the corner, signed in by the login cookie. */
export function ChatPreview({ ownerName }: { ownerName: string }) {
  useEffect(() => {
    const script = document.createElement("script");
    script.src = WIDGET_SCRIPT;
    script.dataset.apiKey = "preview"; // tells the server to use the login
    script.dataset.baseUrl = window.location.origin;
    script.dataset.ownerName = ownerName;
    document.body.appendChild(script);
    return () => {
      script.remove();
      // Taking the element out also throws away the conversation on screen.
      document.querySelector(WIDGET_TAG)?.remove();
    };
  }, [ownerName]);
  return null;
}
