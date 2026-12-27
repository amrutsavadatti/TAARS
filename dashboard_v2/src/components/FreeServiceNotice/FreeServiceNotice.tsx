// Warns an owner on the server's model when that model is a free service.
import { useEffect, useState } from "react";
import { request } from "../../api/client";

/** Sent on `window` after the owner changes their model. */
export const MODEL_CHANGED = "model-changed";

export function FreeServiceNotice() {
  const [service, setService] = useState("");

  useEffect(() => {
    function look() {
      request<{ provider: string; free_service: string }>("GET", "/model")
        .then((choice) => setService(choice.provider ? "" : choice.free_service))
        // The rest of the screen reports a server that can't be reached.
        .catch(() => {});
    }
    look();
    window.addEventListener(MODEL_CHANGED, look);
    return () => window.removeEventListener(MODEL_CHANGED, look);
  }, []);

  if (!service) return null;
  return (
    <p className="notice">
      You're using the free model that comes with this app. Your documents and your visitors'
      questions are sent to {service}'s free service, which may keep them. Don't upload anything
      private. To use your own model and key, open <strong>Model</strong>.
    </p>
  );
}
