import { type FormEvent, useEffect, useState } from "react";
import { request } from "../../api/client";
import { MODEL_CHANGED } from "../FreeServiceNotice/FreeServiceNotice";

interface Choice {
  providers: { id: string; name: string }[];
  provider: string;
  model: string;
  available: boolean;
}

export function ModelScreen() {
  const [choice, setChoice] = useState<Choice | null>(null);
  const [provider, setProvider] = useState("");
  const [model, setModel] = useState("");
  const [apiKey, setApiKey] = useState("");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  function arrived(found: Choice) {
    setChoice(found);
    setProvider(found.provider);
    setModel(found.model);
    setApiKey("");
  }

  useEffect(() => {
    request<Choice>("GET", "/model")
      .then(arrived)
      .catch((failure: Error) => setError(failure.message));
  }, []);

  async function save(event: FormEvent) {
    event.preventDefault();
    setError("");
    setNotice("");
    setBusy(true);
    try {
      arrived(await request<Choice>("PUT", "/model", { provider, model, api_key: apiKey }));
      window.dispatchEvent(new Event(MODEL_CHANGED));
      setNotice(provider ? "Tested and saved." : "Saved. The server's model is used.");
    } catch (failure) {
      setError((failure as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const keyIsSaved = !!provider && provider === choice?.provider;

  return (
    <>
      <h1>Language model</h1>
      <p>Choose which model reads your documents and answers your visitors.</p>
      {!choice && !error && <p>Loading…</p>}
      {choice && !choice.available && (
        <p role="alert">This server can't store API keys yet: SECRETS_KEY isn't set.</p>
      )}
      {choice && (
        <form onSubmit={save}>
          <label>
            Provider
            <select value={provider} onChange={(event) => setProvider(event.target.value)}>
              <option value="">The server's model</option>
              {choice.providers.map((option) => (
                <option key={option.id} value={option.id}>
                  {option.name}
                </option>
              ))}
            </select>
          </label>
          {provider && (
            <>
              <label>
                Model name
                <input
                  required
                  value={model}
                  onChange={(event) => setModel(event.target.value)}
                  placeholder="As the provider writes it"
                />
              </label>
              <label>
                API key
                <input
                  type="password"
                  autoComplete="off"
                  required={!keyIsSaved}
                  value={apiKey}
                  onChange={(event) => setApiKey(event.target.value)}
                  placeholder={keyIsSaved ? "Saved. Leave empty to keep it" : ""}
                />
              </label>
              <p className="muted">
                Your documents and your visitors' questions are sent to this provider. Some free
                services keep what they receive or train on it, so read their terms first.
              </p>
            </>
          )}
          <button className="primary" disabled={busy || (!!provider && !choice.available)}>
            {busy ? "Testing…" : provider ? "Test and save" : "Save"}
          </button>
        </form>
      )}
      {notice && <p role="status">{notice}</p>}
      {error && <p role="alert">{error}</p>}
    </>
  );
}
