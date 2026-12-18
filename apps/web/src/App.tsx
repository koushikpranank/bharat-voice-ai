import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  AudioLines,
  Headphones,
  FlaskConical,
  Plus,
  Settings2,
  Volume2,
  X,
} from "lucide-react";
import { Api, type Capabilities, type Language, type Voice } from "./api";
import { VoiceStudio } from "./VoiceStudio";
import { ProfileStudio } from "./ProfileStudio";
import { ConversationStudio } from "./ConversationStudio";
import { WorkspaceSettings } from "./WorkspaceSettings";
import { LanguageSelect, VoiceSelect } from "./StudioFields";
import { ModelLab } from "./ModelLab";

type Page = "voices" | "playground" | "conversation" | "settings" | "research";
const navigation = [
  { id: "playground", label: "Voice Studio", icon: Volume2 },
  { id: "voices", label: "Voice enrollment", icon: AudioLines },
  { id: "conversation", label: "Assistant", icon: Headphones },
  { id: "settings", label: "Settings", icon: Settings2 },
  { id: "research", label: "Model lab", icon: FlaskConical },
] as const;
const initialLanguages = [
  { language_code: "te-IN", name: "Telugu", native: "తెలుగు" },
  { language_code: "hi-IN", name: "Hindi", native: "हिन्दी" },
  { language_code: "ta-IN", name: "Tamil", native: "தமிழ்" },
  { language_code: "kn-IN", name: "Kannada", native: "ಕನ್ನಡ" },
  { language_code: "ml-IN", name: "Malayalam", native: "മലയാളം" },
].map((language) => ({ ...language, readiness: "unvalidated" }));
const pageCopy: Record<Page, { title: string; description: string }> = {
  research: {
    title: "Model lab",
    description:
      "Training progress, speech datasets and cross-language evaluation.",
  },
  voices: {
    title: "Voice studio",
    description: "Add a recording. Save your voice. Try it out.",
  },
  playground: {
    title: "Voice Studio",
    description: "Choose a voice. Fine-tune its delivery. Save your profile.",
  },
  conversation: {
    title: "Assistant",
    description: "Ask a question, or start a voice conversation.",
  },
  settings: {
    title: "Workspace settings",
    description: "View your speech engines and workspace activity.",
  },
};

export default function App() {
  const [page, setPage] = useState<Page>("playground"),
    [role, setRole] = useState("");
  const [advancedNavigation, setAdvancedNavigation] = useState(false);
  const [ready, setReady] = useState(false),
    [opening, setOpening] = useState(true);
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
    api = useMemo(() => new Api(), []);
  const selected = voices.find((voice) => voice.id === voiceId),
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
  const load = useCallback(
    async (signal?: AbortSignal) => {
      const [profiles, locales, engines, principal] = await Promise.all([
        api.request<Voice[]>("/v1/voices", "GET", undefined, signal),
        api.request<Language[]>("/v1/languages", "GET", undefined, signal),
        api.request<Capabilities>("/v1/capabilities", "GET", undefined, signal),
        api.request<{ role: string }>("/v1/me", "GET", undefined, signal),
      ]);
      if (signal?.aborted) return;
      setVoices(profiles);
      setLanguages(locales);
      setCapabilities(engines);
      setRole(principal.role);
      setReady(true);
      setVoiceId((current) =>
        profiles.some((voice) => voice.id === current)
          ? current
          : profiles[0]?.id || "",
      );
    },
    [api],
  );
  useEffect(() => {
    const controller = new AbortController();
    void load(controller.signal)
      .catch((failure) => {
        if (!controller.signal.aborted)
          setError(
            failure instanceof Error
              ? failure.message
              : "The studio could not open.",
          );
      })
      .finally(() => {
        if (!controller.signal.aborted) setOpening(false);
      });
    return () => controller.abort();
  }, [load]);
  async function refresh() {
    await load();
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
            go("playground");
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
          {navigation
            .filter(
              (item) =>
                advancedNavigation || !["voices", "research"].includes(item.id),
            )
            .map(({ id, label, icon: Icon }) => (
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
          <button
            aria-expanded={advancedNavigation}
            onClick={() => setAdvancedNavigation(!advancedNavigation)}
          >
            <Settings2 size={19} aria-hidden="true" />
            Advanced
          </button>
        </nav>
        <div className="sidebar-footer">
          <span className="workspace-marker">B</span>
          <span>
            Team workspace
            <small>Internal studio</small>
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
          <span className="workspace-hint">Internal workspace</span>
        </header>
        <main id="main">
          <div className="page-heading">
            <div>
              <h1>{pageCopy[page].title}</h1>
              <p>{pageCopy[page].description}</p>
            </div>
            {ready && canEdit && page === "voices" && (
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
          {!ready ? (
            <section className="welcome-panel">
              <span className="welcome-icon">
                <AudioLines size={34} aria-hidden="true" />
              </span>
              <h2>{opening ? "Opening your studio…" : "Studio unavailable"}</h2>
              <p>
                {opening
                  ? "Loading your voices and speech engines."
                  : "Make sure the local API is running, then try again."}
              </p>
              {!opening && (
                <button
                  className="primary"
                  disabled={busy}
                  onClick={() => void run(refresh)}
                >
                  Try again
                </button>
              )}
            </section>
          ) : (
            <>
              {page !== "settings" &&
                page !== "research" &&
                page !== "playground" && (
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
                <ProfileStudio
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
                  key={`${voiceId}:${language}`}
                  api={api}
                  voice={selected}
                  language={language}
                  role={role}
                  capabilities={capabilities}
                  run={run}
                  onError={setError}
                />
              )}
              {page === "settings" && (
                <WorkspaceSettings
                  role={role}
                  capabilities={capabilities}
                  busy={busy}
                  run={run}
                  refresh={refresh}
                  api={api}
                />
              )}
              {page === "research" && <ModelLab api={api} />}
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
