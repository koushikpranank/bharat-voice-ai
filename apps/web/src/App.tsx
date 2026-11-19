import { useMemo, useRef, useState } from "react";
import {
  AudioLines,
  Headphones,
  Plus,
  Settings2,
  Volume2,
  X,
} from "lucide-react";
import { Api, type Capabilities, type Language, type Voice } from "./api";
import { VoiceStudio } from "./VoiceStudio";
import { SpeechPlayground } from "./SpeechPlayground";
import { ConversationStudio } from "./ConversationStudio";
import { ConnectionSettings } from "./ConnectionSettings";
import { LanguageSelect, VoiceSelect } from "./StudioFields";

type Page = "voices" | "playground" | "conversation" | "settings";
const navigation = [
  { id: "voices", label: "Voices", icon: AudioLines },
  { id: "playground", label: "Playground", icon: Volume2 },
  { id: "conversation", label: "Assistant", icon: Headphones },
  { id: "settings", label: "Settings", icon: Settings2 },
] as const;
const initialLanguages = [
  { language_code: "te-IN", name: "Telugu", native: "తెలుగు" },
  { language_code: "hi-IN", name: "Hindi", native: "हिन्दी" },
  { language_code: "ta-IN", name: "Tamil", native: "தமிழ்" },
  { language_code: "kn-IN", name: "Kannada", native: "ಕನ್ನಡ" },
  { language_code: "ml-IN", name: "Malayalam", native: "മലയാളം" },
].map((language) => ({ ...language, readiness: "unvalidated" }));
const pageCopy: Record<Page, { title: string; description: string }> = {
  voices: {
    title: "Voice studio",
    description: "Add a recording. Save your voice. Try it out.",
  },
  playground: {
    title: "Speech playground",
    description: "Turn your words into speech with a saved voice.",
  },
  conversation: {
    title: "Assistant",
    description: "Ask a question, or start a voice conversation.",
  },
  settings: {
    title: "Workspace settings",
    description: "Manage your connection and speech engines.",
  },
};

export default function App() {
  const [page, setPage] = useState<Page>("voices"),
    [token, setToken] = useState(""),
    [role, setRole] = useState("");
  const [voices, setVoices] = useState<Voice[]>([]),
    [voiceId, setVoiceId] = useState(""),
    [languages, setLanguages] = useState<Language[]>(initialLanguages),
    [language, setLanguage] = useState("te-IN");
  const [capabilities, setCapabilities] = useState<Capabilities | null>(null),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [notice, setNotice] = useState("");
  const [newName, setNewName] = useState(""),
    [authorized, setAuthorized] = useState(false);
  const dialog = useRef<HTMLDialogElement>(null),
    api = useMemo(() => new Api(token), [token]);
  const connected = !!token,
    selected = voices.find((voice) => voice.id === voiceId),
    canEdit = ["admin", "enroller"].includes(role);
  function go(next: Page) {
    setPage(next);
    setError("");
    setNotice("");
  }
  async function run(task: () => Promise<void>) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await task();
    } catch (failure) {
      setError(
        failure instanceof Error
          ? failure.message
          : "Something went wrong. Please try again.",
      );
    } finally {
      setBusy(false);
    }
  }
  async function load(credential: string) {
    const client = new Api(credential);
    const [profiles, locales, engines, principal] = await Promise.all([
      client.request<Voice[]>("/v1/voices"),
      client.request<Language[]>("/v1/languages"),
      client.request<Capabilities>("/v1/capabilities"),
      client.request<{ role: string }>("/v1/me"),
    ]);
    setVoices(profiles);
    setLanguages(locales);
    setCapabilities(engines);
    setRole(principal.role);
    setVoiceId((current) =>
      profiles.some((voice) => voice.id === current)
        ? current
        : profiles[0]?.id || "",
    );
  }
  async function connect(credential: string) {
    await load(credential);
    setToken(credential);
    setNotice("Connected to your workspace.");
  }
  async function refresh() {
    await load(token);
  }
  function disconnect() {
    setToken("");
    setRole("");
    setVoices([]);
    setVoiceId("");
    setCapabilities(null);
    setNotice("");
    setError("");
  }
  async function createVoice() {
    if (!newName.trim() || !authorized)
      throw new Error("Enter a name and confirm speaker permission.");
    const created = await api.request<Voice>("/v1/voices", "POST", {
      name: newName.trim(),
      speaker_id: `internal-${crypto.randomUUID()}`,
    });
    try {
      await api.request(`/v1/voices/${created.id}/permission`, "POST", {
        speaker_authorized: true,
      });
    } finally {
      await refresh();
      setVoiceId(created.id);
    }
    setPage("voices");
    dialog.current?.close();
    setNewName("");
    setAuthorized(false);
    setNotice("Voice created. Add a clear recording to get started.");
  }
  return (
    <div className="app">
      <a className="skip" href="#main">
        Skip to content
      </a>
      <aside className="sidebar">
        <a
          href="#"
          className="brand"
          onClick={(event) => {
            event.preventDefault();
            go("voices");
          }}
        >
          <span className="brand-icon">
            <AudioLines size={23} aria-hidden="true" />
          </span>
          <span>
            Bharat Voice<small>INTERNAL STUDIO</small>
          </span>
        </a>
        <nav aria-label="Main navigation">
          {navigation.map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              className={page === id ? "selected" : ""}
              aria-current={page === id ? "page" : undefined}
              onClick={() => go(id)}
            >
              <Icon size={19} aria-hidden="true" />
              {label}
            </button>
          ))}
        </nav>
        <div className="sidebar-footer">
          <span className="workspace-marker">B</span>
          <span>
            Team workspace
            <small>{connected ? "Connected" : "Local development"}</small>
          </span>
        </div>
      </aside>
      <div className="main-shell">
        <header className="topbar">
          <span>
            Workspace /{" "}
            <strong>
              {navigation.find((item) => item.id === page)?.label}
            </strong>
          </span>
          <button className="connection-button" onClick={() => go("settings")}>
            <span className={`connection-dot ${connected ? "on" : ""}`} />
            {connected ? "Connected" : "Connect workspace"}
          </button>
        </header>
        <main id="main">
          <div className="page-heading">
            <div>
              <h1>{pageCopy[page].title}</h1>
              <p>{pageCopy[page].description}</p>
            </div>
            {connected && canEdit && page === "voices" && (
              <button
                className="primary"
                onClick={() => {
                  setError("");
                  dialog.current?.showModal();
                }}
              >
                <Plus size={18} aria-hidden="true" />
                New voice
              </button>
            )}
          </div>
          {error && (
            <div className="alert error" role="alert">
              {error}
              <button aria-label="Dismiss error" onClick={() => setError("")}>
                <X size={17} />
              </button>
            </div>
          )}
          {notice && (
            <div className="alert" role="status">
              {notice}
            </div>
          )}
          {!connected && page !== "settings" ? (
            <section className="welcome-panel">
              <span className="welcome-icon">
                <AudioLines size={34} aria-hidden="true" />
              </span>
              <h2>Your voice workspace</h2>
              <p>
                Connect once to add voices, generate speech, and use your
                assistant.
              </p>
              <button className="primary" onClick={() => go("settings")}>
                Connect workspace
              </button>
            </section>
          ) : (
            <>
              {connected && page !== "settings" && (
                <div className="studio-toolbar">
                  <VoiceSelect
                    voices={voices}
                    value={voiceId}
                    onChange={setVoiceId}
                  />
                  <LanguageSelect
                    languages={languages}
                    value={language}
                    onChange={setLanguage}
                  />
                  {page === "voices" && (
                    <button
                      className="text-button refresh-button"
                      disabled={busy}
                      onClick={() => void run(refresh)}
                    >
                      Refresh
                    </button>
                  )}
                </div>
              )}
              {page === "voices" && (
                <VoiceStudio
                  key={`${voiceId}:${language}`}
                  api={api}
                  voice={selected}
                  role={role}
                  language={language}
                  busy={busy}
                  run={run}
                  refresh={refresh}
                  onError={setError}
                  onNotice={setNotice}
                  onTry={() => go("playground")}
                />
              )}
              {page === "playground" && (
                <SpeechPlayground
                  key={`${voiceId}:${language}`}
                  api={api}
                  voice={selected}
                  language={language}
                  role={role}
                  capabilities={capabilities}
                  busy={busy}
                  run={run}
                  onSettings={() => go("settings")}
                />
              )}
              {page === "conversation" && (
                <ConversationStudio
                  key={`${voiceId}:${language}:${token}`}
                  api={api}
                  token={token}
                  voice={selected}
                  language={language}
                  role={role}
                  capabilities={capabilities}
                  run={run}
                  onError={setError}
                />
              )}
              {page === "settings" && (
                <ConnectionSettings
                  connected={connected}
                  role={role}
                  capabilities={capabilities}
                  busy={busy}
                  run={run}
                  onConnect={connect}
                  onDisconnect={disconnect}
                  api={api}
                />
              )}
            </>
          )}
          <footer>
            <span>Bharat Voice AI</span>
            <span>Internal workspace</span>
          </footer>
        </main>
      </div>
      <dialog ref={dialog} className="create-dialog">
        <form
          onSubmit={(event) => {
            event.preventDefault();
            void run(createVoice);
          }}
        >
          <div className="section-title">
            <h2>New voice</h2>
            <button
              className="icon-button"
              type="button"
              aria-label="Close new voice dialog"
              onClick={() => dialog.current?.close()}
            >
              <X size={20} />
            </button>
          </div>
          <label>
            Voice name
            <input
              autoFocus
              value={newName}
              onChange={(event) => setNewName(event.target.value)}
              required
              maxLength={100}
              placeholder="e.g. Telugu team voice"
            />
          </label>
          <label className="check-label">
            <input
              type="checkbox"
              checked={authorized}
              onChange={(event) => setAuthorized(event.target.checked)}
              required
            />
            This is my voice, or the speaker has authorized internal use.
          </label>
          {error && (
            <p className="destructive" role="alert">
              {error}
            </p>
          )}
          <button
            className="primary full"
            disabled={busy || !authorized || !newName.trim()}
          >
            {busy ? "Creating…" : "Create voice"}
          </button>
        </form>
      </dialog>
    </div>
  );
}
