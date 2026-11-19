import { useCallback, useEffect, useRef, useState } from "react";
import {
  Activity,
  AudioLines,
  Check,
  CheckCircle2,
  ChevronRight,
  Download,
  FlaskConical,
  Globe2,
  Headphones,
  KeyRound,
  Layers3,
  Mic,
  Plus,
  Radio,
  Settings2,
  ShieldCheck,
  Square,
  Trash2,
  Volume2,
  X,
} from "lucide-react";
import {
  Api,
  type Generation,
  type Language,
  type Trial,
  type Voice,
} from "./api";
import { AudioPreview, Recorder } from "./Recorder";
import { ReasoningPreview } from "./ReasoningPreview";
import { TrialReviewCard } from "./TrialReviewCard";
import { ConsentEvidence } from "./ConsentEvidence";
import { voiceActions } from "./voiceActions";

type Page =
  | "overview"
  | "voices"
  | "playground"
  | "conversation"
  | "quality"
  | "settings";
type Capability = {
  stt: { configured: boolean; backend: string };
  llm: { configured: boolean; model: string };
  tts: { configured: boolean };
  analysis: string;
  release_status: string;
};
type Message = {
  transcript: string;
  reply: string;
  timings_ms: Record<string, number>;
};
const defaults = [
  { language_code: "te-IN", name: "Telugu", native: "తెలుగు" },
  { language_code: "hi-IN", name: "Hindi", native: "हिन्दी" },
  { language_code: "ta-IN", name: "Tamil", native: "தமிழ்" },
  { language_code: "kn-IN", name: "Kannada", native: "ಕನ್ನಡ" },
  { language_code: "ml-IN", name: "Malayalam", native: "മലയാളം" },
];
const samples: Record<string, string> = {
  "te-IN": "నమస్కారం, మీకు ఎలా సహాయం చేయగలను?",
  "hi-IN": "नमस्ते, मैं आपकी कैसे मदद कर सकता हूँ?",
  "ta-IN": "வணக்கம், உங்களுக்கு எப்படி உதவ முடியும்?",
  "kn-IN": "ನಮಸ್ಕಾರ, ನಿಮಗೆ ಹೇಗೆ ಸಹಾಯ ಮಾಡಬಹುದು?",
  "ml-IN": "നമസ്കാരം, നിങ്ങളെ എങ്ങനെ സഹായിക്കാം?",
};
const nav = [
  { id: "overview", label: "Overview", icon: Layers3 },
  { id: "voices", label: "Voice studio", icon: AudioLines },
  { id: "playground", label: "Speech playground", icon: Volume2 },
  { id: "conversation", label: "Conversation", icon: Headphones },
  { id: "quality", label: "Quality & review", icon: FlaskConical },
  { id: "settings", label: "Connection", icon: Settings2 },
] as const;
const styleOptions = [
  "neutral",
  "calm",
  "friendly",
  "empathetic",
  "questioning",
  "informative",
];

function Badge({
  children,
  kind = "",
}: {
  children: React.ReactNode;
  kind?: string;
}) {
  return <span className={`badge ${kind}`}>{children}</span>;
}
function Wave({ large = false }: { large?: boolean }) {
  return (
    <div className={`wave ${large ? "large" : ""}`} aria-hidden="true">
      {Array.from({ length: large ? 75 : 35 }, (_, i) => (
        <span
          key={i}
          style={{
            height: `${14 + Math.abs(Math.sin(i * 1.31) * Math.cos(i * 0.17)) * 75}%`,
          }}
        />
      ))}
    </div>
  );
}

export default function App() {
  const [page, setPage] = useState<Page>("overview"),
    [token, setToken] = useState(""),
    [keyInput, setKeyInput] = useState(""),
    [connected, setConnected] = useState(false),
    [role, setRole] = useState("");
  const [languages, setLanguages] = useState<Language[]>(
      defaults.map((x) => ({ ...x, readiness: "unvalidated" })),
    ),
    [voices, setVoices] = useState<Voice[]>([]),
    [voiceId, setVoiceId] = useState("");
  const [cap, setCap] = useState<Capability | null>(null),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [notice, setNotice] = useState("");
  const [language, setLanguage] = useState("te-IN"),
    [style, setStyle] = useState("neutral"),
    [audio, setAudio] = useState<Blob | null>(null),
    [transcript, setTranscript] = useState(""),
    [confirmed, setConfirmed] = useState(false);
  const [scope, setScope] = useState(
      "Synthetic voice generation for my organization’s assistant, until consent is withdrawn. Recordings are private and can be exported or deleted.",
    ),
    [evidence, setEvidence] = useState(""),
    [attested, setAttested] = useState(false),
    [reviewNote, setReviewNote] = useState("");
  const [speechText, setSpeechText] = useState(samples["te-IN"]),
    [generated, setGenerated] = useState<Generation | null>(null),
    [playbackBlob, setPlaybackBlob] = useState<Blob | null>(null),
    [trials, setTrials] = useState<Trial[]>([]);
  const [sessionId, setSessionId] = useState(""),
    [sessionState, setSessionState] = useState("Not connected"),
    [messages, setMessages] = useState<Message[]>([]),
    [turnText, setTurnText] = useState(""),
    [outputLanguage, setOutputLanguage] = useState("");
  const [audit, setAudit] = useState<
    { id: string; action: string; actor_id: string; timestamp: number }[]
  >([]);
  const createDialog = useRef<HTMLDialogElement>(null),
    [name, setName] = useState(""),
    [speaker, setSpeaker] = useState("");
  const socket = useRef<WebSocket | null>(null),
    playback = useRef<HTMLAudioElement | null>(null),
    playbackUrl = useRef(""),
    turnEpoch = useRef(0);
  const api = new Api(token),
    selected = voices.find((v) => v.id === voiceId);
  const availability = voiceActions({
    voice: selected,
    role,
    language,
    style,
    ttsConfigured: cap?.tts.configured ?? false,
  });
  const refresh = useCallback(async (credential: string) => {
    const client = new Api(credential);
    const [v, l, c, me] = await Promise.all([
      client.request<Voice[]>("/v1/voices"),
      client.request<Language[]>("/v1/languages"),
      client.request<Capability>("/v1/capabilities"),
      client.request<{ role: string }>("/v1/me"),
    ]);
    setVoices(v);
    setLanguages(l);
    setCap(c);
    setRole(me.role);
    setConnected(true);
    setVoiceId((current) =>
      v.some((item) => item.id === current) ? current : v[0]?.id || "",
    );
  }, []);
  async function action(fn: () => Promise<void>) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await fn();
    } catch (err) {
      setError(err instanceof Error ? err.message : "The request failed.");
    } finally {
      setBusy(false);
    }
  }
  async function loadTrials() {
    if (voiceId)
      setTrials(await api.request<Trial[]>(`/v1/voices/${voiceId}/trials`));
  }
  useEffect(() => {
    setAudio(null);
    setConfirmed(false);
    setTrials([]);
    setGenerated(null);
    setPlaybackBlob(null);
    if (token && voiceId)
      void new Api(token)
        .request<Trial[]>(`/v1/voices/${voiceId}/trials`)
        .then(setTrials)
        .catch(() => {});
  }, [voiceId, token]);
  useEffect(() => {
    setSpeechText(samples[language]);
  }, [language]);
  useEffect(
    () => () => {
      socket.current?.close();
      if (playbackUrl.current) URL.revokeObjectURL(playbackUrl.current);
    },
    [],
  );
  useEffect(() => {
    socket.current?.close();
    socket.current = null;
    setSessionId("");
    setSessionState("Not connected");
    turnEpoch.current++;
    playback.current?.pause();
  }, [voiceId, language, outputLanguage, token]);
  function go(next: Page) {
    setPage(next);
    setError("");
    setNotice("");
  }
  function newVoice() {
    if (!connected) {
      go("settings");
      setNotice("Connect your workspace before creating a voice.");
      return;
    }
    createDialog.current?.showModal();
  }
  async function connect() {
    await refresh(keyInput.trim());
    setToken(keyInput.trim());
    setKeyInput("");
    setNotice("Connected. Your credential stays in this tab’s memory.");
  }
  async function createVoice(event: React.FormEvent) {
    event.preventDefault();
    await action(async () => {
      const v = await api.request<Voice>("/v1/voices", "POST", {
        name,
        speaker_id: speaker,
      });
      await refresh(token);
      setVoiceId(v.id);
      setPage("voices");
      setName("");
      setSpeaker("");
      createDialog.current?.close();
      setNotice("Voice created. Capture permission before adding recordings.");
    });
  }
  async function download(path: string, filename: string) {
    const blob = await api.blob(path),
      url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  async function synthesize(trial = false) {
    const reason = trial
      ? availability.trialReason
      : availability.synthesisReason;
    if (reason) throw new Error(reason);
    const path = trial ? `/v1/voices/${voiceId}/trials` : "/v1/tts/synthesize";
    const result = await api.request<Generation>(path, "POST", {
      voice_id: voiceId,
      text: speechText,
      language_code: language,
      style,
    });
    setGenerated(result);
    setPlaybackBlob(await api.blob(result.audio_url));
    if (trial) await loadTrials();
  }
  function stopPlayback() {
    turnEpoch.current++;
    playback.current?.pause();
    if (socket.current?.readyState === WebSocket.OPEN)
      socket.current.send(JSON.stringify({ event: "interrupt" }));
    else if (sessionId)
      void api
        .request(`/v1/sessions/${sessionId}/interrupt`, "POST")
        .catch(() => {});
    setSessionState(sessionId ? "Interrupted" : "Not connected");
  }
  async function startSession() {
    if (!selected) throw new Error("Select an active voice.");
    socket.current?.close();
    const session = await api.request<{ id: string }>("/v1/sessions", "POST", {
      voice_id: voiceId,
      input_language: language,
      output_language: outputLanguage || null,
    });
    setSessionId(session.id);
    setMessages([]);
    const ticket = await api.request<{ ticket: string }>(
      `/v1/sessions/${session.id}/ticket`,
      "POST",
    );
    const ws = new WebSocket(
      `${location.protocol === "https:" ? "wss:" : "ws:"}//${location.host}/v1/sessions/${session.id}/events?ticket=${encodeURIComponent(ticket.ticket)}`,
    );
    socket.current = ws;
    setSessionState("Connecting");
    ws.onmessage = (event) => {
      const value = JSON.parse(event.data);
      if (value.event === "ready") setSessionState("Ready");
      if (value.event === "processing") setSessionState("Processing");
      if (value.event === "interrupted") setSessionState("Ready");
      if (value.event === "error") {
        setError(value.detail);
        setSessionState("Ready");
      }
      if (value.event === "turn_completed") {
        const epoch = turnEpoch.current;
        setMessages((current) => [...current, value]);
        setSessionState("Ready");
        setGenerated(value);
        void api
          .blob(value.audio_url)
          .then((blob) => {
            if (epoch !== turnEpoch.current) return;
            if (playbackUrl.current) URL.revokeObjectURL(playbackUrl.current);
            playbackUrl.current = URL.createObjectURL(blob);
            if (playback.current) playback.current.src = playbackUrl.current;
          })
          .catch((err) => setError(err.message));
      }
    };
    ws.onclose = () => {
      if (socket.current === ws) {
        setSessionState("Disconnected");
        setSessionId("");
      }
    };
    ws.onerror = () =>
      setError(
        "The session connection failed. Check API connectivity and current consent.",
      );
  }
  function sendTurn(text: string) {
    if (socket.current?.readyState !== WebSocket.OPEN) {
      setError("Start a session first.");
      return;
    }
    turnEpoch.current++;
    socket.current.send(JSON.stringify({ text, language_code: language }));
    setTurnText("");
  }
  async function endSession() {
    stopPlayback();
    socket.current?.close();
    if (sessionId) await api.request(`/v1/sessions/${sessionId}`, "DELETE");
    setSessionId("");
    setSessionState("Not connected");
  }
  const connectedVoices = voices.filter((v) => v.status === "active").length;

  return (
    <div className="app">
      <a href="#main" className="skip">
        Skip to content
      </a>
      <aside className="sidebar">
        <a
          className="brand"
          href="#"
          onClick={(e) => {
            e.preventDefault();
            go("overview");
          }}
        >
          <span className="brand-icon">
            <AudioLines size={25} />
          </span>
          <span>
            bharat<span className="brand-small">VOICE AI</span>
          </span>
        </a>
        <div className="workspace-label">YOUR WORKSPACE</div>
        <nav aria-label="Main navigation">
          {nav.map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              onClick={() => go(id)}
              aria-current={page === id ? "page" : undefined}
              className={page === id ? "selected" : ""}
            >
              <Icon size={19} aria-hidden="true" />
              {label}
              {id === "voices" && (
                <span className="nav-count">{voices.length}</span>
              )}
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="private-note">
            <ShieldCheck size={21} aria-hidden="true" />
            <strong>Your voice. Your permission.</strong>
            <p>Private enrollment with consent at every step.</p>
          </div>
          <button className="workspace-profile" onClick={() => go("settings")}>
            <span className="avatar">B</span>
            <span>
              Bharat workspace
              <small>
                {connected ? `${role} · connected` : "Local development"}
              </small>
            </span>
            <Settings2 size={16} aria-hidden="true" />
          </button>
        </div>
      </aside>
      <div className="main-shell">
        <header className="topbar">
          <div className="breadcrumb">
            Workspace <ChevronRight size={14} aria-hidden="true" />
            <strong>{nav.find((n) => n.id === page)?.label}</strong>
          </div>
          <div className="top-actions">
            <Badge kind="neutral">Development pilot</Badge>
            <button
              className="connection-button"
              onClick={() => go("settings")}
            >
              <span className={`connection-dot ${connected ? "on" : ""}`} />
              {connected ? "Connected" : "Connect API"}
            </button>
          </div>
        </header>
        <main id="main">
          <div className="page-heading">
            <div>
              <p className="eyebrow">BHARAT VOICE AI / STUDIO</p>
              <h1>
                {page === "overview"
                  ? "A voice that feels like you."
                  : page === "voices"
                    ? "Your voice, thoughtfully captured."
                    : page === "playground"
                      ? "Bring your words to life."
                      : page === "conversation"
                        ? "A conversation in your language."
                        : page === "quality"
                          ? "Listen. Measure. Improve."
                          : "Connect your workspace."}
              </h1>
              <p className="subtitle">
                {page === "overview"
                  ? "Create a permitted voice. Speak across languages. Build with confidence."
                  : page === "voices"
                    ? "From permission to a reusable voice profile, one clear step at a time."
                    : page === "playground"
                      ? "Generate speech with an approved, same-language reference."
                      : page === "conversation"
                        ? "A synthetic voice assistant powered by your approved voice profile."
                        : page === "quality"
                          ? "Human review comes before activation. Language readiness requires real evidence."
                          : "Keep your recordings private and your model connections explicit."}
              </p>
            </div>
            {page !== "settings" && (
              <button className="primary" onClick={newVoice}>
                <Plus size={18} aria-hidden="true" />
                New voice
              </button>
            )}
          </div>
          {error && (
            <div className="alert error" role="alert">
              <strong>Couldn’t complete this step.</strong> {error}
              <button aria-label="Dismiss error" onClick={() => setError("")}>
                <X size={18} />
              </button>
            </div>
          )}
          {notice && (
            <div className="alert" role="status">
              {notice}
            </div>
          )}
          {page === "overview" && (
            <>
              <section className="hero">
                <div className="hero-copy">
                  <Badge kind="hero-badge">
                    <AudioLines size={13} aria-hidden="true" />
                    VOICES, WITH PERMISSION
                  </Badge>
                  <h2>
                    Familiar voice.
                    <br />
                    New possibilities.
                  </h2>
                  <p>
                    A multilingual voice studio built for the way India speaks.
                    Start with a voice that’s yours to use.
                  </p>
                  <button className="hero-button" onClick={newVoice}>
                    <Mic size={17} aria-hidden="true" />
                    Create your first voice
                  </button>
                  <span className="hero-foot">
                    <ShieldCheck size={14} aria-hidden="true" />
                    Consent first. Private by design.
                  </span>
                </div>
                <div className="hero-art">
                  <div className="orbit orbit-one" />
                  <div className="orbit orbit-two" />
                  <div className="wave-card">
                    <div className="wave-card-top">
                      <span className="mini-logo">
                        <AudioLines size={19} />
                      </span>
                      <span>One voice. Many languages.</span>
                      <Volume2 size={17} />
                    </div>
                    <Wave large />
                    <div className="language-ribbon">
                      <span>నమస్కారం</span>
                      <span>नमस्ते</span>
                      <span>வணக்கம்</span>
                    </div>
                  </div>
                  <div className="floating-chip">
                    <ShieldCheck size={15} aria-hidden="true" />
                    Authorized voices only
                  </div>
                </div>
              </section>
              <section className="stats" aria-label="Workspace status">
                <div>
                  <AudioLines aria-hidden="true" />
                  <span>
                    Voice profiles
                    <strong>{voices.length.toString().padStart(2, "0")}</strong>
                  </span>
                  <small>{connectedVoices} activated</small>
                </div>
                <div>
                  <Globe2 aria-hidden="true" />
                  <span>
                    Configured languages<strong>05</strong>
                  </span>
                  <small>Quality validation pending</small>
                </div>
                <div>
                  <Activity aria-hidden="true" />
                  <span>
                    Inference providers
                    <strong>
                      {cap
                        ? [
                            cap.stt.configured,
                            cap.llm.configured,
                            cap.tts.configured,
                          ].filter(Boolean).length
                        : 0}
                      <em> / 3</em>
                    </strong>
                  </span>
                  <small>
                    {connected
                      ? "See connection settings"
                      : "Connect to inspect"}
                  </small>
                </div>
              </section>
              <section className="section-block">
                <div className="section-title">
                  <div>
                    <h2>Your voices</h2>
                    <p>
                      Every great conversation starts with a familiar voice.
                    </p>
                  </div>
                  <button className="text-button" onClick={() => go("voices")}>
                    Open voice studio <ChevronRight size={15} />
                  </button>
                </div>
                {voices.length ? (
                  <div className="voice-grid">
                    {voices.slice(0, 3).map((v) => (
                      <button
                        className="voice-card"
                        key={v.id}
                        onClick={() => {
                          setVoiceId(v.id);
                          go("voices");
                        }}
                      >
                        <span className="voice-avatar">
                          {v.name.slice(0, 1).toUpperCase()}
                        </span>
                        <Badge kind={v.status === "active" ? "success" : ""}>
                          {v.status}
                        </Badge>
                        <h3>{v.name}</h3>
                        <p>
                          {v.supported_reference_languages.length} reference
                          languages · Consent {v.consent.status}
                        </p>
                        <Wave />
                      </button>
                    ))}
                  </div>
                ) : (
                  <div className="empty-voices">
                    <div className="empty-icon">
                      <AudioLines size={31} />
                    </div>
                    <div>
                      <h3>Make room for your first voice.</h3>
                      <p>
                        Record a consenting speaker and build a voice profile
                        that stays in your control.
                      </p>
                    </div>
                    <button className="secondary" onClick={newVoice}>
                      <Plus size={17} />
                      Create a voice
                    </button>
                  </div>
                )}
              </section>
              <section className="section-block">
                <div className="section-title">
                  <div>
                    <h2>Made for the way India speaks</h2>
                    <p>
                      Five configured languages. Each earns its own quality
                      approval.
                    </p>
                  </div>
                  <Badge>Validation pending</Badge>
                </div>
                <div className="language-grid">
                  {languages.map((l) => (
                    <button
                      key={l.language_code}
                      onClick={() => {
                        setLanguage(l.language_code);
                        go("playground");
                      }}
                    >
                      <span lang={l.language_code}>{l.native}</span>
                      <strong>{l.name}</strong>
                      <small>{l.language_code}</small>
                    </button>
                  ))}
                </div>
              </section>
              <div className="bottom-note">
                <ShieldCheck size={16} />
                Cloned voice quality and real-time performance are measured
                before release.
              </div>
            </>
          )}

          {page === "voices" && (
            <>
              <div className="studio-toolbar">
                <label>
                  Voice profile
                  <select
                    value={voiceId}
                    onChange={(e) => setVoiceId(e.target.value)}
                  >
                    <option value="">Select a voice</option>
                    {voices.map((v) => (
                      <option key={v.id} value={v.id}>
                        {v.name} · {v.status}
                      </option>
                    ))}
                  </select>
                </label>
                {selected && (
                  <>
                    <Badge>{selected.status}</Badge>
                    <Badge
                      kind={
                        selected.consent.status === "verified" ? "success" : ""
                      }
                    >
                      Consent {selected.consent.status}
                    </Badge>
                  </>
                )}
              </div>
              {!selected ? (
                <div className="empty-state">
                  <AudioLines size={38} />
                  <h2>Your studio starts with permission.</h2>
                  <p>Create a voice profile to begin consent and recording.</p>
                  <button className="primary" onClick={newVoice}>
                    Create voice profile
                  </button>
                </div>
              ) : (
                <div className="studio-grid">
                  <div className="stack">
                    <section className="panel">
                      <div className="panel-title">
                        <span className="step-icon">
                          <ShieldCheck size={19} />
                        </span>
                        <div>
                          <h2>Speaker permission</h2>
                          <p>
                            Clear scope, explicit permission, independent
                            verification.
                          </p>
                        </div>
                      </div>
                      {selected.consent.status === "missing" ? (
                        <form
                          onSubmit={(e) => {
                            e.preventDefault();
                            void action(async () => {
                              await api.request(
                                `/v1/voices/${voiceId}/consent`,
                                "POST",
                                {
                                  version: "consent-v1",
                                  scope,
                                  evidence,
                                  speaker_attested: attested,
                                },
                              );
                              await refresh(token);
                              setNotice(
                                "Permission captured. A reviewer must now verify the speaker’s authorization.",
                              );
                            });
                          }}
                        >
                          <label>
                            Permitted use & retention
                            <textarea
                              value={scope}
                              onChange={(e) => setScope(e.target.value)}
                              minLength={20}
                              required
                            />
                          </label>
                          <label>
                            Verification evidence
                            <textarea
                              placeholder="Describe the speaker’s explicit permission and how it was captured. Do not enter unrelated personal information."
                              value={evidence}
                              onChange={(e) => setEvidence(e.target.value)}
                              minLength={20}
                              required
                            />
                          </label>
                          <label className="check-label">
                            <input
                              type="checkbox"
                              checked={attested}
                              onChange={(e) => setAttested(e.target.checked)}
                              required
                            />
                            The speaker explicitly authorizes synthetic voice
                            generation for this scope and understands they can
                            withdraw permission and delete recordings.
                          </label>
                          <button
                            className="primary"
                            disabled={busy || !attested}
                          >
                            Record permission
                          </button>
                        </form>
                      ) : (
                        <>
                          <div className="info-line">
                            <CheckCircle2 size={19} />
                            <span>
                              Consent {selected.consent.status}. Authorization
                              never implies model-quality approval.
                            </span>
                          </div>
                          <ConsentEvidence
                            key={voiceId}
                            api={api}
                            voiceId={voiceId}
                            onError={setError}
                          />
                          {selected.consent.status === "pending" && (
                            <form
                              onSubmit={(e) => {
                                e.preventDefault();
                                void action(async () => {
                                  await api.request(
                                    `/v1/voices/${voiceId}/consent/verify`,
                                    "POST",
                                    { verification_note: reviewNote },
                                  );
                                  await refresh(token);
                                  setNotice(
                                    "Consent independently verified. You can now add reference recordings.",
                                  );
                                });
                              }}
                            >
                              <label>
                                Reviewer verification note
                                <textarea
                                  minLength={20}
                                  required
                                  value={reviewNote}
                                  onChange={(e) =>
                                    setReviewNote(e.target.value)
                                  }
                                  placeholder="Sign in with a reviewer credential and describe the permission checks performed."
                                />
                              </label>
                              <button
                                className="secondary"
                                disabled={busy || role !== "reviewer"}
                              >
                                Verify as reviewer
                              </button>
                              {role !== "reviewer" && (
                                <p className="muted">
                                  Switch to the separate reviewer credential in
                                  Connection.
                                </p>
                              )}
                            </form>
                          )}
                        </>
                      )}
                    </section>
                    <section className="panel">
                      <div className="panel-title">
                        <span className="step-icon">
                          <Mic size={19} />
                        </span>
                        <div>
                          <h2>Reference recording</h2>
                          <p>
                            A clean 8–15 second clip is a useful starting
                            candidate.
                          </p>
                        </div>
                      </div>
                      <div className="field-row">
                        <LanguageSelect
                          languages={languages}
                          value={language}
                          onChange={setLanguage}
                        />
                        <label>
                          Delivery style
                          <select
                            value={style}
                            onChange={(e) => setStyle(e.target.value)}
                          >
                            {styleOptions.map((s) => (
                              <option key={s}>{s}</option>
                            ))}
                          </select>
                        </label>
                      </div>
                      <div className="script-hint">
                        <small>SUGGESTED OPENING · EXTEND NATURALLY</small>
                        <p lang={language}>{samples[language]}</p>
                        <span>
                          Use your own words if needed, then enter exactly what
                          was spoken.
                        </span>
                      </div>
                      <Recorder
                        disabled={
                          busy || selected.consent.status !== "verified"
                        }
                        onError={setError}
                        onAudio={(blob) => {
                          setAudio(blob);
                          setConfirmed(false);
                        }}
                      />
                      <AudioPreview blob={audio} />
                      <form
                        onSubmit={(e) => {
                          e.preventDefault();
                          void action(async () => {
                            if (!audio)
                              throw new Error("Record or upload audio first.");
                            const form = new FormData();
                            form.append("file", audio, "recording");
                            form.append("transcript", transcript);
                            form.append(
                              "transcript_verified",
                              String(confirmed),
                            );
                            form.append("language_code", language);
                            form.append("style", style);
                            await api.request(
                              `/v1/voices/${voiceId}/recordings`,
                              "POST",
                              form,
                            );
                            await refresh(token);
                            setAudio(null);
                            setTranscript("");
                            setConfirmed(false);
                            setNotice(
                              "Reference saved privately. Run audio analysis next.",
                            );
                          });
                        }}
                      >
                        <label>
                          Exact transcript
                          <textarea
                            lang={language}
                            value={transcript}
                            onChange={(e) => {
                              setTranscript(e.target.value);
                              setConfirmed(false);
                            }}
                            required
                            placeholder="Type exactly what is spoken in this recording."
                          />
                        </label>
                        <label className="check-label">
                          <input
                            type="checkbox"
                            checked={confirmed}
                            onChange={(e) => setConfirmed(e.target.checked)}
                            required
                          />
                          I listened to the recording and verified every word.
                        </label>
                        <button
                          className="primary"
                          disabled={
                            busy ||
                            !audio ||
                            !confirmed ||
                            selected.status === "active" ||
                            selected.consent.status !== "verified"
                          }
                        >
                          Save reference recording
                        </button>
                      </form>
                    </section>
                  </div>
                  <div className="stack">
                    <section className="panel">
                      <div className="section-title">
                        <h2>Reference library</h2>
                        <Badge>{selected.recordings.length} clips</Badge>
                      </div>
                      {!selected.recordings.length ? (
                        <p className="muted">
                          Your saved recordings and audio checks will appear
                          here.
                        </p>
                      ) : (
                        selected.recordings.map((r) => (
                          <div className="recording-item" key={r.id}>
                            <div className="section-title">
                              <strong>
                                {r.language_code} · {r.style}
                              </strong>
                              <Badge
                                kind={
                                  r.qc_status === "approved" ? "success" : ""
                                }
                              >
                                {r.qc_status}
                              </Badge>
                            </div>
                            <p>{r.transcript}</p>
                            <small>
                              {(r.duration_ms / 1000).toFixed(1)} seconds
                            </small>
                            <div className="button-row">
                              <button
                                className="text-button"
                                onClick={() =>
                                  void action(async () =>
                                    setAudio(
                                      await api.blob(
                                        `/v1/voices/${voiceId}/recordings/${r.id}/audio`,
                                      ),
                                    ),
                                  )
                                }
                              >
                                Preview reference
                              </button>
                            </div>
                            {r.features &&
                              Object.keys(r.features).length > 0 && (
                                <details>
                                  <summary>Inspect audio analysis</summary>
                                  <pre>
                                    {JSON.stringify(r.features, null, 2)}
                                  </pre>
                                </details>
                              )}
                          </div>
                        ))
                      )}
                      <button
                        className="secondary full"
                        disabled={
                          busy ||
                          !selected.recordings.length ||
                          selected.status === "active"
                        }
                        onClick={() =>
                          void action(async () => {
                            await api.request(
                              `/v1/voices/${voiceId}/analyze`,
                              "POST",
                            );
                            await refresh(token);
                            setNotice(
                              "Analysis finished. Inspect QC and unavailable measurements before trials.",
                            );
                          })
                        }
                      >
                        <Activity size={17} />
                        Analyze recordings
                      </button>
                      <p className="muted">
                        Basic RMS segmentation is a fallback. It does not verify
                        speaker identity or provide word timings.
                      </p>
                    </section>
                    <section className="panel">
                      <h2>Next: hear and review</h2>
                      <p>
                        Generate ten distinct held-out trials per reference
                        language. A reviewer rates identity, pronunciation, and
                        naturalness before activation.
                      </p>
                      <button
                        className="secondary full"
                        onClick={() => go("playground")}
                      >
                        Open speech playground
                      </button>
                    </section>
                    <section className="panel control-panel">
                      <h2>Always in your control</h2>
                      <button
                        className="text-button"
                        disabled={busy || !!availability.exportReason}
                        aria-describedby="export-prerequisites"
                        onClick={() =>
                          void action(async () => {
                            if (availability.exportReason)
                              throw new Error(availability.exportReason);
                            await download(
                              `/v1/voices/${voiceId}/export`,
                              "voice-export.zip",
                            );
                          })
                        }
                      >
                        <Download size={16} />
                        Export voice & recordings
                      </button>
                      <p className="muted" id="export-prerequisites">
                        {availability.exportReason ||
                          "Export is available with verified, current speaker consent."}
                      </p>
                      <button
                        className="text-button"
                        disabled={busy || selected.status !== "active"}
                        onClick={() =>
                          void action(async () => {
                            await api.request(
                              `/v1/voices/${voiceId}/deactivate`,
                              "POST",
                            );
                            await refresh(token);
                          })
                        }
                      >
                        Deactivate for reference changes
                      </button>
                      <button
                        className="text-button destructive"
                        disabled={busy}
                        onClick={() => {
                          if (
                            window.confirm(
                              "Withdraw consent and permanently purge this voice’s recordings and generated audio?",
                            )
                          )
                            void action(async () => {
                              await api.request(
                                `/v1/voices/${voiceId}/revoke`,
                                "POST",
                              );
                              await refresh(token);
                              setNotice(
                                "Consent revoked. Stored voice assets were purged.",
                              );
                            });
                        }}
                      >
                        Revoke permission & purge audio
                      </button>
                      <button
                        className="text-button destructive"
                        disabled={busy}
                        onClick={() => {
                          if (
                            window.confirm(
                              "Permanently delete this voice profile, consent evidence, recordings, and generated audio?",
                            )
                          )
                            void action(async () => {
                              await api.request(
                                `/v1/voices/${voiceId}`,
                                "DELETE",
                              );
                              await refresh(token);
                            });
                        }}
                      >
                        <Trash2 size={16} />
                        Delete voice
                      </button>
                    </section>
                  </div>
                </div>
              )}
            </>
          )}

          {page === "playground" && (
            <div className="studio-grid">
              <section className="panel">
                <h2>Speech playground</h2>
                <p>
                  Trials work after consent and reference QC. Regular synthesis
                  requires an activated voice.
                </p>
                <VoiceSelect
                  voices={voices}
                  value={voiceId}
                  onChange={setVoiceId}
                />
                <div className="field-row">
                  <LanguageSelect
                    languages={languages}
                    value={language}
                    onChange={setLanguage}
                  />
                  <label>
                    Reference style
                    <select
                      value={style}
                      onChange={(e) => setStyle(e.target.value)}
                    >
                      {styleOptions.map((s) => (
                        <option key={s}>{s}</option>
                      ))}
                    </select>
                  </label>
                </div>
                <label>
                  Text to speak
                  <textarea
                    className="speech-text"
                    lang={language}
                    value={speechText}
                    onChange={(e) => setSpeechText(e.target.value)}
                    maxLength={1200}
                  />
                </label>
                <small>{speechText.length} / 1,200 characters</small>
                <div className="button-row">
                  <button
                    className="primary"
                    disabled={
                      busy || !!availability.trialReason || !speechText.trim()
                    }
                    aria-describedby="trial-prerequisites"
                    onClick={() => void action(() => synthesize(true))}
                  >
                    <FlaskConical size={17} />
                    {busy ? "Generating…" : "Generate held-out trial"}
                  </button>
                  <button
                    className="secondary"
                    disabled={
                      busy ||
                      !!availability.synthesisReason ||
                      !speechText.trim()
                    }
                    aria-describedby="synthesis-prerequisites"
                    onClick={() => void action(() => synthesize())}
                  >
                    Synthesize speech
                  </button>
                </div>
                {availability.trialReason && (
                  <p className="muted" id="trial-prerequisites">
                    <strong>Before generating a trial: </strong>
                    {availability.trialReason}
                  </p>
                )}
                {availability.synthesisReason && (
                  <p className="muted" id="synthesis-prerequisites">
                    <strong>Before synthesizing speech: </strong>
                    {availability.synthesisReason}
                  </p>
                )}
                <p className="muted">
                  Reference-guided delivery; no unverified native pitch or speed
                  controls.
                </p>
              </section>
              <section className="panel">
                <div className="panel-title">
                  <Volume2 size={22} />
                  <h2>Your generated speech</h2>
                </div>
                <Wave />
                <AudioPreview blob={playbackBlob} />
                {generated ? (
                  <>
                    <p>{generated.model_version}</p>
                    <p>
                      {generated.language_code} · TTS {generated.timings_ms.tts}{" "}
                      ms
                    </p>
                    <button
                      className="secondary"
                      onClick={() =>
                        void action(() =>
                          download(generated.audio_url, "generated-speech.wav"),
                        )
                      }
                    >
                      <Download size={16} />
                      Download WAV
                    </button>
                    <button
                      className="text-button"
                      onClick={() => go("quality")}
                    >
                      Review generated trials
                    </button>
                  </>
                ) : (
                  <p className="muted">
                    Generate a trial to hear your authorized voice. Missing
                    model connections return a clear error.
                  </p>
                )}
              </section>
            </div>
          )}

          {page === "quality" && (
            <>
              <div className="studio-toolbar">
                <VoiceSelect
                  voices={voices}
                  value={voiceId}
                  onChange={setVoiceId}
                />
                <button
                  className="secondary"
                  disabled={busy || !voiceId}
                  onClick={() => void action(loadTrials)}
                >
                  Refresh trials
                </button>
              </div>
              <div className="quality-banner">
                <ShieldCheck size={26} />
                <div>
                  <h2>Evidence before activation.</h2>
                  <p>
                    Ten distinct held-out trials per reference language, each
                    rated ≥ 4.3/5 with approved identity and pronunciation. This
                    local gate is only a first screening; release still needs
                    blinded native-speaker panels.
                  </p>
                </div>
              </div>
              <section className="panel">
                <div className="section-title">
                  <h2>Human listening review</h2>
                  <Badge>
                    {trials.filter((t) => t.reviewer).length} / {trials.length}{" "}
                    reviewed
                  </Badge>
                </div>
                {!trials.length ? (
                  <div className="empty-state small">
                    <FlaskConical size={30} />
                    <h3>No generated trials yet.</h3>
                    <p>
                      Use a new, unseen sentence in the speech playground for
                      each trial.
                    </p>
                    <button
                      className="secondary"
                      onClick={() => go("playground")}
                    >
                      Generate a trial
                    </button>
                  </div>
                ) : (
                  trials.map((t) => (
                    <TrialReviewCard
                      key={t.id}
                      trial={t}
                      voiceId={voiceId}
                      api={api}
                      reviewer={role === "reviewer"}
                      busy={busy}
                      onListen={() =>
                        void action(async () =>
                          setPlaybackBlob(
                            await api.blob(`/v1/media/${t.media_id}`),
                          ),
                        )
                      }
                      onSave={(fn) =>
                        void action(async () => {
                          await fn();
                          await loadTrials();
                        })
                      }
                    />
                  ))
                )}
                <AudioPreview blob={playbackBlob} />
                <div className="button-row">
                  <button
                    className="primary"
                    disabled={busy || !voiceId || role !== "reviewer"}
                    onClick={() =>
                      void action(async () => {
                        await api.request(
                          `/v1/voices/${voiceId}/approve`,
                          "POST",
                        );
                        await refresh(token);
                        setNotice(
                          "Voice activated after the initial trial gate. Commercial readiness still requires release evidence.",
                        );
                      })
                    }
                  >
                    <CheckCircle2 size={17} />
                    Activate reviewed voice
                  </button>
                  <span className="muted">Reviewer credential required</span>
                </div>
              </section>
              <section className="panel release-panel">
                <h2>Five-language release gates</h2>
                <div className="language-grid">
                  {languages.map((l) => (
                    <div key={l.language_code}>
                      <strong>{l.name}</strong>
                      <Badge>Evidence pending</Badge>
                      <p>
                        STT accuracy, voice identity, naturalness,
                        pronunciation, and latency require real measurements.
                      </p>
                    </div>
                  ))}
                </div>
              </section>
            </>
          )}

          {page === "conversation" && (
            <>
              <ReasoningPreview
                token={token}
                language={language}
                onError={setError}
              />
              <div className="studio-grid">
                <section className="panel">
                  <div className="panel-title">
                    <Radio size={21} />
                    <h2>Conversation session</h2>
                    <Badge>{sessionState}</Badge>
                  </div>
                  <VoiceSelect
                    voices={voices.filter((v) => v.status === "active")}
                    value={voiceId}
                    onChange={setVoiceId}
                  />
                  <div className="field-row">
                    <LanguageSelect
                      label="Input language"
                      languages={languages}
                      value={language}
                      onChange={setLanguage}
                    />
                    <label>
                      Output language
                      <select
                        value={outputLanguage}
                        onChange={(e) => setOutputLanguage(e.target.value)}
                      >
                        <option value="">Follow input language</option>
                        {languages.map((l) => (
                          <option key={l.language_code} value={l.language_code}>
                            {l.name}
                          </option>
                        ))}
                      </select>
                    </label>
                  </div>
                  <div className="button-row">
                    <button
                      className="primary"
                      disabled={
                        busy || !!sessionId || selected?.status !== "active"
                      }
                      onClick={() => void action(startSession)}
                    >
                      <Headphones size={17} />
                      Start session
                    </button>
                    <button
                      className="secondary"
                      disabled={!sessionId}
                      onClick={() => void action(endSession)}
                    >
                      End session
                    </button>
                    <button
                      className="danger"
                      disabled={!sessionId}
                      onClick={stopPlayback}
                    >
                      <Square size={16} />
                      Interrupt & stop
                    </button>
                  </div>
                  <div className="conversation-box" aria-live="polite">
                    {!messages.length ? (
                      <div className="empty-state small">
                        <Headphones size={35} />
                        <h3>Ready when you are.</h3>
                        <p>
                          Start a session with an activated voice, then record
                          or type a message.
                        </p>
                      </div>
                    ) : (
                      messages.map((m, i) => (
                        <div className="message-pair" key={i}>
                          <div className="user-message">
                            <small>YOU</small>
                            <p>{m.transcript}</p>
                          </div>
                          <div className="assistant-message">
                            <small>SYNTHETIC ASSISTANT</small>
                            <p>{m.reply}</p>
                            <span>
                              {m.timings_ms.end_to_response_ready} ms to
                              response ready
                            </span>
                          </div>
                        </div>
                      ))
                    )}
                  </div>
                  <Recorder
                    disabled={!sessionId}
                    onError={setError}
                    onStart={stopPlayback}
                    onAudio={(blob) => {
                      if (socket.current?.readyState === WebSocket.OPEN)
                        socket.current.send(blob);
                      else setError("Start a connected session first.");
                    }}
                  />
                  <form
                    className="text-turn"
                    onSubmit={(e) => {
                      e.preventDefault();
                      sendTurn(turnText);
                    }}
                  >
                    <label>
                      Your message
                      <input
                        value={turnText}
                        onChange={(e) => setTurnText(e.target.value)}
                        maxLength={1200}
                        required
                        placeholder="Type a message in the selected language"
                      />
                    </label>
                    <button
                      className="secondary"
                      disabled={
                        !sessionId ||
                        !turnText.trim() ||
                        sessionState === "Processing"
                      }
                    >
                      Send
                    </button>
                  </form>
                  <audio controls ref={playback} aria-label="Assistant reply" />
                </section>
                <div className="stack">
                  <section className="panel">
                    <h2>The path to a spoken answer</h2>
                    <ol className="pipeline">
                      <li>Capture a complete audio turn</li>
                      <li>Recognize speech and route language</li>
                      <li>Generate a short, grounded response</li>
                      <li>Select an authorized voice reference</li>
                      <li>Synthesize and play the reply</li>
                    </ol>
                    <p className="muted">
                      Push-to-talk prototype. Model-level audio streaming,
                      automatic turn detection, and WebRTC remain unvalidated.
                    </p>
                  </section>
                  <section className="panel">
                    <h2>Clear boundaries</h2>
                    <p>
                      This assistant discloses synthetic speech. It can search
                      configured, approved knowledge; it cannot make payments,
                      create bookings, or invent order status.
                    </p>
                    <p>
                      Session text is retained only for short-lived context.
                      Close the session to clear it.
                    </p>
                  </section>
                </div>
              </div>
            </>
          )}

          {page === "settings" && (
            <div className="studio-grid">
              <div className="stack">
                <section className="panel">
                  <div className="panel-title">
                    <KeyRound size={22} />
                    <h2>Workspace access</h2>
                  </div>
                  <p>
                    Use a credential from your local <code>.env</code>.
                    Credentials remain in memory and clear when this tab
                    reloads.
                  </p>
                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      void action(connect);
                    }}
                  >
                    <label>
                      API credential
                      <input
                        type="password"
                        value={keyInput}
                        onChange={(e) => setKeyInput(e.target.value)}
                        autoComplete="off"
                        placeholder="Paste your admin or reviewer credential"
                        required
                      />
                    </label>
                    <div className="button-row">
                      <button
                        className="primary"
                        disabled={busy || !keyInput.trim()}
                      >
                        {busy ? "Connecting…" : "Connect workspace"}
                      </button>
                      <button
                        type="button"
                        className="secondary"
                        disabled={!connected}
                        onClick={() => {
                          socket.current?.close();
                          setToken("");
                          setConnected(false);
                          setVoices([]);
                          setCap(null);
                          setVoiceId("");
                          setRole("");
                          setTrials([]);
                          setAudio(null);
                          setPlaybackBlob(null);
                          setGenerated(null);
                          setMessages([]);
                        }}
                      >
                        Disconnect
                      </button>
                    </div>
                  </form>
                  {connected && (
                    <div className="info-line">
                      <CheckCircle2 size={18} />
                      Connected as {role}. Switch credentials here for
                      independent review.
                    </div>
                  )}
                </section>
                <section className="panel">
                  <h2>Provider connections</h2>
                  <p>
                    Model configuration stays on the API server. No model
                    credentials are sent to this browser.
                  </p>
                  {[
                    [
                      "Speech recognition",
                      cap?.stt.configured,
                      cap?.stt.backend,
                    ],
                    [
                      "Language model",
                      cap?.llm.configured,
                      cap?.llm.model || "Ollama",
                    ],
                    [
                      "Registered voice synthesis",
                      cap?.tts.configured,
                      "IndicF5 worker",
                    ],
                  ].map(([label, configured, backend]) => (
                    <div className="provider-row" key={String(label)}>
                      <div>
                        <strong>{label}</strong>
                        <p>{backend || "Awaiting API connection"}</p>
                      </div>
                      <Badge kind={configured ? "success" : ""}>
                        {configured
                          ? "Configured · not verified"
                          : "Not configured"}
                      </Badge>
                    </div>
                  ))}
                  <p className="muted">
                    “Configured” reports settings only. Run the benchmark
                    harness to establish actual model readiness.
                  </p>
                </section>
              </div>
              <div className="stack">
                <section className="panel">
                  <h2>Run locally</h2>
                  <p>
                    From the repository root, create your environment, apply
                    migrations, and start the API. Run the React studio in a
                    second terminal.
                  </p>
                  <pre>
                    python scripts/bootstrap.py{"\n"}python -m alembic upgrade
                    head{"\n"}python -m uvicorn apps.api.main:app{"\n"}
                    {"\n"}cd apps/web{"\n"}npm install{"\n"}npm run dev
                  </pre>
                  <p>
                    Full setup, worker configuration, and release requirements
                    are in <code>docs/RUNBOOK.md</code>.
                  </p>
                </section>
                <section className="panel">
                  <div className="section-title">
                    <h2>Recent audit activity</h2>
                    <button
                      className="text-button"
                      disabled={!connected || busy}
                      onClick={() =>
                        void action(async () =>
                          setAudit(await api.request("/v1/audit")),
                        )
                      }
                    >
                      Refresh
                    </button>
                  </div>
                  {audit.length ? (
                    audit.slice(0, 12).map((a) => (
                      <div className="audit-row" key={a.id}>
                        <strong>{a.action}</strong>
                        <small>
                          {a.actor_id} ·{" "}
                          {new Date(a.timestamp * 1000).toLocaleString()}
                        </small>
                      </div>
                    ))
                  ) : (
                    <p className="muted">
                      Refresh to inspect your tenant’s activity. Private speech
                      text is excluded.
                    </p>
                  )}
                </section>
              </div>
            </div>
          )}
          <footer>
            <span>BHARAT VOICE AI</span>
            <span>Built for familiar voices. Designed around consent.</span>
            <Badge>v0.1 · pilot</Badge>
          </footer>
        </main>
      </div>
      <dialog ref={createDialog} className="create-dialog">
        <form onSubmit={createVoice}>
          <div className="section-title">
            <h2>Create a voice profile</h2>
            <button
              type="button"
              className="icon-button"
              aria-label="Close create voice dialog"
              onClick={() => createDialog.current?.close()}
            >
              <X size={20} />
            </button>
          </div>
          <p>Start with a speaker who explicitly authorizes this use.</p>
          <label>
            Voice name
            <input
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
              maxLength={100}
              autoFocus
              placeholder="e.g. Customer care voice"
            />
          </label>
          <label>
            Speaker reference ID
            <input
              value={speaker}
              onChange={(e) => setSpeaker(e.target.value)}
              required
              maxLength={100}
              placeholder="Your internal speaker identifier"
            />
          </label>
          <p className="muted">
            Creating a profile does not grant consent or train a voice model.
          </p>
          {error && (
            <p role="alert" className="destructive">
              {error}
            </p>
          )}
          <button className="primary full" disabled={busy}>
            Create profile
          </button>
        </form>
      </dialog>
    </div>
  );
}

function LanguageSelect({
  languages,
  value,
  onChange,
  label = "Language",
}: {
  languages: Language[];
  value: string;
  onChange: (value: string) => void;
  label?: string;
}) {
  return (
    <label>
      {label}
      <select value={value} onChange={(e) => onChange(e.target.value)}>
        {languages.map((l) => (
          <option key={l.language_code} value={l.language_code}>
            {l.name} · {l.native}
          </option>
        ))}
      </select>
    </label>
  );
}
function VoiceSelect({
  voices,
  value,
  onChange,
}: {
  voices: Voice[];
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <label>
      Voice profile
      <select value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">Select a voice</option>
        {voices.map((v) => (
          <option key={v.id} value={v.id}>
            {v.name} · {v.status}
          </option>
        ))}
      </select>
    </label>
  );
}
