import { type FormEvent, useState } from "react";
import { type Account, login, signup } from "../../api/client";

export function SignIn({ onSignedIn }: { onSignedIn: (account: Account) => void }) {
  const [creating, setCreating] = useState(false);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      onSignedIn(await (creating ? signup(name, email, password) : login(email, password)));
    } catch (failure) {
      setError((failure as Error).message);
      setBusy(false);
    }
  }

  function swap() {
    setCreating(!creating);
    setError("");
  }

  return (
    <main className="card">
      <h1>{creating ? "Create an account" : "Sign in"}</h1>
      <form onSubmit={submit}>
        {creating && (
          <label>
            Your name
            <input
              autoComplete="name"
              required
              maxLength={100}
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
          </label>
        )}
        <label>
          Email
          <input
            type="email"
            autoComplete="username"
            required
            value={email}
            onChange={(event) => setEmail(event.target.value)}
          />
        </label>
        <label>
          Password
          <input
            type="password"
            autoComplete={creating ? "new-password" : "current-password"}
            required
            minLength={creating ? 10 : undefined}
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
        </label>
        {creating && <p className="muted">At least 10 characters.</p>}
        {error && <p role="alert">{error}</p>}
        <button className="primary" disabled={busy}>
          {busy ? "Please wait…" : creating ? "Create account" : "Sign in"}
        </button>
      </form>
      <button type="button" className="switch" disabled={busy} onClick={swap}>
        {creating ? "I already have an account" : "Create an account"}
      </button>
    </main>
  );
}
