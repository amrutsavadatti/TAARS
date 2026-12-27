import { useCallback, useEffect, useState } from "react";
import { AnswersScreen } from "../AnswersScreen/AnswersScreen";
import { type Account, ApiError, logout, me, whenSignedOut } from "../../api/client";
import { DocumentsScreen } from "../DocumentsScreen/DocumentsScreen";
import { ChatPreview } from "../ChatPreview/ChatPreview";
import { ProfileScreen } from "../ProfileScreen/ProfileScreen";
import { SignIn } from "../SignIn/SignIn";
import { WidgetScreen } from "../WidgetScreen/WidgetScreen";

type State =
  | { kind: "loading" }
  | { kind: "signedOut" }
  | { kind: "signedIn"; account: Account }
  | { kind: "error"; message: string };

const TABS = ["Profile", "Documents", "Answers", "Widget"] as const;
type Tab = (typeof TABS)[number];
const ICONS: Record<Tab, string> = { Profile: "👤", Documents: "📄", Answers: "💬", Widget: "🧩" };

export function App() {
  const [state, setState] = useState<State>({ kind: "loading" });
  const [signOutError, setSignOutError] = useState("");
  const [tab, setTab] = useState<Tab>("Profile");
  const [opened, setOpened] = useState<Tab[]>(["Profile"]);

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
      <ChatPreview ownerName={state.account.name} />
      <div className="shell">
      <aside className="sidebar">
        <div className="brand">TAARS</div>
        <nav>
          {TABS.map((name) => (
            <button
              key={name}
              className="tab"
              aria-current={tab === name ? "page" : undefined}
              onClick={() => {
                setTab(name);
                setOpened((seen) => (seen.includes(name) ? seen : [...seen, name]));
              }}
            >
              <span aria-hidden="true">{ICONS[name]}</span>
              {name}
            </button>
          ))}
        </nav>
        <div className="account">
          <span>{state.account.name}</span>
          <button onClick={() => void signOut()}>Sign out</button>
        </div>
      </aside>
      <main className="page">
        {signOutError && <p role="alert">{signOutError}</p>}
        {/* Hidden, not removed, so unsaved work survives a look at another tab. */}
        <div hidden={tab !== "Profile"}>
          <ProfileScreen />
        </div>
        {opened.includes("Documents") && (
          <div hidden={tab !== "Documents"}>
            <DocumentsScreen />
          </div>
        )}
        {opened.includes("Answers") && (
          <div hidden={tab !== "Answers"}>
            <AnswersScreen active={tab === "Answers"} />
          </div>
        )}
        {opened.includes("Widget") && (
          <div hidden={tab !== "Widget"}>
            <WidgetScreen ownerName={state.account.name} />
          </div>
        )}
      </main>
      </div>
    </>
  );
}
