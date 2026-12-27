import { type ChangeEvent, useEffect, useState } from "react";
import { request } from "../../api/client";
import { toSquarePng } from "./toSquarePng";

interface Avatar {
  image: string;
}

export function WidgetAvatar() {
  const [image, setImage] = useState("");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(true); // until the saved picture has arrived

  useEffect(() => {
    request<Avatar>("GET", "/avatar")
      .then((avatar) => setImage(avatar.image))
      .catch((failure: Error) => setError(failure.message))
      .finally(() => setBusy(false));
  }, []);

  async function save(make: () => string | Promise<string>) {
    setError("");
    setNotice("");
    setBusy(true);
    try {
      const saved = await request<Avatar>("PUT", "/avatar", { image: await make() });
      setImage(saved.image);
      setNotice("Saved. Close and reopen the chat to see it.");
    } catch (failure) {
      setError((failure as Error).message);
    } finally {
      setBusy(false);
    }
  }

  function choose(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = ""; // so that the same file can be chosen again
    if (file) void save(() => toSquarePng(file));
  }

  return (
    <section>
      <h2>Chat picture</h2>
      <p className="muted">
        Shown at the top of the chat. Anyone who can use your chat can see it.
      </p>
      {image && <img src={image} alt="Your chat picture" className="size-16 rounded-full" />}
      <label>
        Choose a picture
        <input type="file" accept="image/png,image/jpeg,image/webp" disabled={busy} onChange={choose} />
      </label>
      {image && (
        <button type="button" disabled={busy} onClick={() => void save(() => "")}>
          Remove picture
        </button>
      )}
      {notice && <p role="status">{notice}</p>}
      {error && <p role="alert">{error}</p>}
    </section>
  );
}
