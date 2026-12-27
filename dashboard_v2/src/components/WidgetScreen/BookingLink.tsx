import { type FormEvent, useEffect, useState } from "react";
import { request } from "../../api/client";

interface Booking {
  url: string;
}

export function BookingLink() {
  const [url, setUrl] = useState("");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(true); // until the saved link has arrived

  useEffect(() => {
    request<Booking>("GET", "/booking")
      .then((booking) => setUrl(booking.url))
      .catch((failure: Error) => setError(failure.message))
      .finally(() => setBusy(false));
  }, []);

  async function save(event: FormEvent) {
    event.preventDefault();
    setError("");
    setNotice("");
    setBusy(true);
    try {
      const saved = await request<Booking>("PUT", "/booking", { url });
      setUrl(saved.url);
      setNotice(saved.url ? "Saved. Visitors will be offered a video chat." : "Removed.");
    } catch (failure) {
      setError((failure as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={save}>
      <h2>Video chat booking</h2>
      <p className="muted">
        Paste your booking link from Calendly, Cal.com or any other service. Visitors are offered it
        after their 3rd answer, and every 6 answers after that. Leave it empty to switch this off.
      </p>
      <label>
        Booking link
        <input
          type="url"
          placeholder="https://cal.com/your-name"
          value={url}
          onChange={(event) => setUrl(event.target.value)}
        />
      </label>
      <button disabled={busy}>Save link</button>
      {notice && <p role="status">{notice}</p>}
      {error && <p role="alert">{error}</p>}
    </form>
  );
}
