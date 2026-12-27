import { useCallback, useEffect, useState } from "react";
import { AnswersScreen } from "../AnswersScreen/AnswersScreen";
import { type Account, ApiError, logout, me, whenSignedOut } from "../../api/client";
import { DocumentsScreen } from "../DocumentsScreen/DocumentsScreen";
import { type Destination, HomeScreen } from "../HomeScreen/HomeScreen";
import { ChatPreview } from "../ChatPreview/ChatPreview";
import { FreeServiceNotice } from "../FreeServiceNotice/FreeServiceNotice";
import { ModelScreen } from "../ModelScreen/ModelScreen";
import { ProfileScreen } from "../ProfileScreen/ProfileScreen";
import { SignIn } from "../SignIn/SignIn";
import { WidgetScreen } from "../WidgetScreen/WidgetScreen";

type State =
  | { kind: "loading" }
  | { kind: "signedOut" }
  | { kind: "signedIn"; account: Account }
  | { kind: "error"; message: string };

const TABS = ["Home", "Profile", "Documents", "Answers", "Widget", "Model"] as const;
type Tab = (typeof TABS)[number];
const ICONS: Record<Tab, string> = { Home: "🏠", Profile: "👤", Documents: "📄", Answers: "💬", Widget: "🧩", Model: "🧠" };

export function App() {
  const [state, setState] = useState<State>({ kind: "loading" });
  const [signOutError, setSignOutError] = useState("");
  const [tab, setTab] = useState<Tab>("Home");
  const [opened, setOpened] = useState<Tab[]>(["Home"]);
  // Where Home last sent the owner, until that screen has acted on it.
  const [destination, setDestination] = useState<Destination | null>(null);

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

  /** The name can be changed on the profile, and is shown all over. */
  const rename = (name: string) =>
    setState((now) =>
      now.kind === "signedIn" ? { ...now, account: { ...now.account, name } } : now,
    );

  function show(name: Tab) {
    setTab(name);
    setOpened((seen) => (seen.includes(name) ? seen : [...seen, name]));
  }

  function go(next: Destination) {
    setDestination(next);
    show(next.to === "profile" ? "Profile" : next.to === "answers" ? "Answers" : "Documents");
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
              onClick={() => show(name)}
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
        <div hidden={tab !== "Home"}>
          <HomeScreen name={state.account.name} active={tab === "Home"} onGo={go} />
        </div>
        {opened.includes("Profile") && (
          <div hidden={tab !== "Profile"}>
            <ProfileScreen onSaved={rename} />
          </div>
        )}
        {opened.includes("Documents") && (
          <div hidden={tab !== "Documents"}>
            <FreeServiceNotice />
            <DocumentsScreen
              destination={destination}
              onArrived={() => setDestination(null)}
            />
          </div>
        )}
        {opened.includes("Answers") && (
          <div hidden={tab !== "Answers"}>
            <AnswersScreen
              active={tab === "Answers"}
              showGaps={destination?.to === "answers"}
              onArrived={() => setDestination(null)}
            />
          </div>
        )}
        {opened.includes("Model") && (
          <div hidden={tab !== "Model"}>
            <FreeServiceNotice />
            <ModelScreen />
          </div>
        )}
        {opened.includes("Widget") && (
          <div hidden={tab !== "Widget"}>
            <WidgetScreen />
          </div>
        )}
      </main>
      </div>
    </>
  );
}
