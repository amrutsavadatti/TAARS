import { useCallback, useEffect, useState } from "react";
import { type Account, ApiError, logout, me, whenSignedOut } from "./api";
import { SignIn } from "./SignIn";

type State =
  | { kind: "loading" }
  | { kind: "signedOut" }
  | { kind: "signedIn"; account: Account }
  | { kind: "error"; message: string };

export function App() {
  const [state, setState] = useState<State>({ kind: "loading" });
  const [signOutError, setSignOutError] = useState("");

  const load = useCallback(async () => {
    setState({ kind: "loading" });
    try {
      setState({ kind: "signedIn", account: await me() });
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        setState({ kind: "signedOut" });
      } else {
        setState({ kind: "error", message: (error as Error).message });
      }
    }
  }, []);

  useEffect(() => {
    whenSignedOut(() => setState({ kind: "signedOut" }));
    void load();
  }, [load]);

  async function signOut() {
    setSignOutError("");
    try {
      await logout();
      setState({ kind: "signedOut" });
    } catch (error) {
      // Saying nothing would leave them believing they had signed out.
      setSignOutError(`You're still signed in. ${(error as Error).message}`);
    }
  }

  if (state.kind === "loading") return <p className="status">Loading…</p>;
  if (state.kind === "error") {
    return (
      <main className="card">
        <p role="alert">{state.message}</p>
        <button onClick={() => void load()}>Try again</button>
      </main>
    );
  }
  if (state.kind === "signedOut") {
    return <SignIn onSignedIn={(account) => setState({ kind: "signedIn", account })} />;
  }
  return (
    <>
      <header>
        <strong>TAARS</strong>
        <span>{state.account.name}</span>
        <button onClick={() => void signOut()}>Sign out</button>
      </header>
      <main>
        {signOutError && <p role="alert">{signOutError}</p>}
        <h1>Welcome, {state.account.name}</h1>
        <p>Signed in as {state.account.email}.</p>
      </main>
    </>
  );
}
