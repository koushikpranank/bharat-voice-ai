import { useEffect, useRef, useState } from "react";
import { Headphones, Square } from "lucide-react";
import { Api, type Capabilities, type Generation, type Voice } from "./api";
import { Recorder } from "./Recorder";
import { ReasoningPreview } from "./ReasoningPreview";
import { type RunAction } from "./StudioFields";
import { voiceActions } from "./voiceActions";

type Turn = Generation & { transcript: string; reply: string };
export function ConversationStudio({
  api,
  voice,
  language,
  role,
  capabilities,
  run,
  onError,
}: {
  api: Api;
  voice: Voice | undefined;
  language: string;
  role: string;
  capabilities: Capabilities | null;
  run: RunAction;
  onError: (message: string) => void;
}) {
  const [mode, setMode] = useState<"text" | "voice" | "piper" | null>(null),
    [session, setSession] = useState(""),
    [processing, setProcessing] = useState(false),
    [messages, setMessages] = useState<Turn[]>([]),
    [text, setText] = useState(""),
    [mood, setMood] = useState("off"),
    [audioUrl, setAudioUrl] = useState("");
  const sessionRef = useRef(""),
    generation = useRef(0),
    player = useRef<HTMLAudioElement>(null),
    objectUrl = useRef("");
  const piperVoices =
    language === "te-IN"
      ? (capabilities?.standard_tts?.voices?.filter(
          (voice) => voice.configured,
        ) ?? [])
      : [];
  const activeMode = mode ?? (piperVoices.length ? "piper" : "text");
  const reason = voiceActions({
    voice,
    role,
    language,
    style: "neutral",
    ttsConfigured: capabilities?.tts.configured ?? false,
    internal: true,
  }).synthesisReason;
  useEffect(
    () => () => {
      generation.current++;
      player.current?.pause();
      if (objectUrl.current) URL.revokeObjectURL(objectUrl.current);
      if (sessionRef.current)
        void api
          .request(`/v1/sessions/${sessionRef.current}`, "DELETE")
          .catch(() => {});
    },
    [api],
  );
  function interrupt() {
    generation.current++;
    player.current?.pause();
    setProcessing(false);
    if (sessionRef.current)
      void api
        .request(`/v1/sessions/${sessionRef.current}/interrupt`, "POST")
        .catch((error) => onError(error.message));
  }
  async function start() {
    if (reason) throw new Error(reason);
    const created = await api.request<{ id: string }>("/v1/sessions", "POST", {
      voice_id: voice!.id,
      input_language: language,
    });
    sessionRef.current = created.id;
    setSession(created.id);
    setMessages([]);
  }
  async function end() {
    interrupt();
    const id = sessionRef.current;
    if (id) await api.request(`/v1/sessions/${id}`, "DELETE");
    sessionRef.current = "";
    setSession("");
  }
  async function send(input: string | Blob) {
    const id = sessionRef.current;
    if (!id) {
      onError("Start a voice conversation first.");
      return;
    }
    const current = ++generation.current;
    setProcessing(true);
    onError("");
    try {
      let result: Turn;
      if (input instanceof Blob) {
        const form = new FormData();
        form.append("file", input, "turn");
        form.append("language_code", language);
        form.append("mood", mood);
        result = await api.request<Turn>(
          `/v1/sessions/${id}/audio`,
          "POST",
          form,
        );
      } else
        result = await api.request<Turn>(`/v1/sessions/${id}/turn`, "POST", {
          text: input,
          language_code: language,
          mood,
        });
      if (generation.current !== current) return;
      const blob = await api.blob(result.audio_url);
      if (generation.current !== current) return;
      if (objectUrl.current) URL.revokeObjectURL(objectUrl.current);
      objectUrl.current = URL.createObjectURL(blob);
      setAudioUrl(objectUrl.current);
      setMessages((previous) => [...previous, result]);
      setText("");
    } catch (error) {
      if (generation.current === current)
        onError(error instanceof Error ? error.message : "The turn failed.");
    } finally {
      if (generation.current === current) setProcessing(false);
    }
  }
  return (
    <>
      <div className="mode-switch" aria-label="Assistant mode">
        {piperVoices.length > 0 && (
          <button
            className={activeMode === "piper" ? "selected" : ""}
            aria-pressed={activeMode === "piper"}
            onClick={() => {
              interrupt();
              setMode("piper");
            }}
          >
            Voice assistant
          </button>
        )}
        <button
          className={activeMode === "text" ? "selected" : ""}
          aria-pressed={activeMode === "text"}
          onClick={() => {
            interrupt();
            setMode("text");
          }}
        >
          Text assistant
        </button>
        {capabilities?.tts.configured && (
          <button
            className={activeMode === "voice" ? "selected" : ""}
            aria-pressed={activeMode === "voice"}
            onClick={() => setMode("voice")}
          >
            Recorded voice assistant
          </button>
        )}
      </div>
      {activeMode !== "voice" ? (
        <ReasoningPreview
          key={activeMode}
          api={api}
          language={language}
          onError={onError}
          piperVoices={activeMode === "piper" ? piperVoices : undefined}
          progressive={capabilities?.standard_tts?.progressive ?? false}
        />
      ) : (
        <section className="panel conversation-panel">
          <div className="section-title">
            <h2>Talk with your voice</h2>
            <span className="badge">
              {processing
                ? "Thinking…"
                : session
                  ? "Connected"
                  : "Ready to start"}
            </span>
          </div>
          <label>
            Reply tone
            <select
              value={mood}
              onChange={(event) => setMood(event.target.value)}
              disabled={processing}
            >
              <option value="auto">Auto — follow text sentiment</option>
              <option value="calm">Calm</option>
              <option value="warm">Warm</option>
              <option value="empathetic">Gentle and empathetic</option>
              <option value="off">Default</option>
            </select>
          </label>
          <div className="button-row">
            <button
              className="primary"
              disabled={!!session || !!reason}
              onClick={() => void run(start)}
            >
              <Headphones size={17} aria-hidden="true" />
              Start conversation
            </button>
            <button
              className="secondary"
              disabled={!session}
              onClick={() => void run(end)}
            >
              End
            </button>
            <button
              className="secondary"
              disabled={!session}
              onClick={interrupt}
            >
              <Square size={16} aria-hidden="true" />
              Stop reply
            </button>
          </div>
          {!session && reason && <p className="muted">{reason}</p>}
          <div className="conversation-box" aria-live="polite">
            {!messages.length ? (
              <p className="muted">
                Start a conversation, then record or type a message.
              </p>
            ) : (
              messages.map((message, index) => (
                <div className="message-pair" key={index}>
                  <div className="user-message">
                    <small>YOU</small>
                    <p>{message.transcript}</p>
                  </div>
                  <div className="assistant-message">
                    <small>ASSISTANT · SYNTHETIC VOICE</small>
                    <p>{message.reply}</p>
                  </div>
                </div>
              ))
            )}
          </div>
          <Recorder
            disabled={!session}
            onStart={interrupt}
            onAudio={(blob) => void send(blob)}
            onError={onError}
          />
          <form
            className="text-turn"
            onSubmit={(event) => {
              event.preventDefault();
              void send(text);
            }}
          >
            <label>
              Message
              <input
                lang={language}
                value={text}
                onChange={(event) => setText(event.target.value)}
                required
                maxLength={1200}
              />
            </label>
            <button
              className="secondary"
              disabled={!session || processing || !text.trim()}
            >
              Send
            </button>
          </form>
          {audioUrl && (
            <audio
              controls
              ref={player}
              src={audioUrl}
              aria-label="Assistant reply"
            />
          )}
        </section>
      )}
    </>
  );
}
