import { useState } from "react";
import { Download, Volume2 } from "lucide-react";
import { Api, type Capabilities, type Generation, type Voice } from "./api";
import { AudioPreview } from "./Recorder";
import { downloadBlob, type RunAction } from "./StudioFields";
import { voiceActions } from "./voiceActions";

const samples: Record<string, string> = {
  "te-IN": "నమస్కారం, మీకు ఎలా సహాయం చేయగలను?",
  "hi-IN": "नमस्ते, मैं आपकी कैसे मदद कर सकता हूँ?",
  "ta-IN": "வணக்கம், உங்களுக்கு எப்படி உதவ முடியும்?",
  "kn-IN": "ನಮಸ್ಕಾರ, ನಿಮಗೆ ಹೇಗೆ ಸಹಾಯ ಮಾಡಬಹುದು?",
  "ml-IN": "നമസ്കാരം, നിങ്ങളെ എങ്ങനെ സഹായിക്കാം?",
};
export function SpeechPlayground({
  api,
  voice,
  language,
  role,
  capabilities,
  busy,
  run,
  onSettings,
}: {
  api: Api;
  voice: Voice | undefined;
  language: string;
  role: string;
  capabilities: Capabilities | null;
  busy: boolean;
  run: RunAction;
  onSettings: () => void;
}) {
  const [text, setText] = useState(samples[language] || ""),
    [style, setStyle] = useState("neutral"),
    [delivery, setDelivery] = useState("calm"),
    [referenceLanguage, setReferenceLanguage] = useState(language),
    [mode, setMode] = useState<"standard" | "cloned">(
      language === "te-IN" ? "standard" : "cloned",
    ),
    [audio, setAudio] = useState<Blob | null>(null),
    [result, setResult] = useState<Generation | null>(null);
  const cloneReason = voiceActions({
    voice,
    role,
    language: capabilities?.tts.experimental_cross_language
      ? referenceLanguage
      : language,
    style,
    ttsConfigured: capabilities?.tts.configured ?? false,
    internal: true,
  }).synthesisReason;
  const standard = mode === "standard";
  const reason = standard
    ? language !== "te-IN"
      ? "The standard voice supports Telugu. Choose Telugu above."
      : !["admin", "operator"].includes(role)
        ? "Your workspace role cannot generate speech."
        : !capabilities?.standard_tts?.configured
          ? "Install the local standard voice once from Settings."
          : null
    : cloneReason;
  async function generate() {
    if (reason) throw new Error(reason);
    setAudio(null);
    setResult(null);
    if (standard) {
      setAudio(
        await api.blob("/v1/tts/standard", "POST", {
          text,
          language_code: language,
          delivery,
        }),
      );
      return;
    }
    const generated = await api.request<Generation>(
      "/v1/tts/synthesize",
      "POST",
      {
        voice_id: voice!.id,
        text,
        language_code: language,
        style,
        ...(capabilities?.tts.experimental_cross_language &&
        referenceLanguage !== language
          ? {
              reference_language: referenceLanguage,
              experimental_cross_language: true,
            }
          : {}),
      },
    );
    setAudio(await api.blob(generated.audio_url));
    setResult(generated);
  }
  return (
    <div className="studio-grid">
      <section className="panel">
        <h2>
          {standard ? "Generate Telugu speech" : "What should your voice say?"}
        </h2>
        <form
          onSubmit={(event) => {
            event.preventDefault();
            void run(generate);
          }}
        >
          <label>
            Voice type
            <select
              value={mode}
              onChange={(event) => {
                setMode(event.target.value as "standard" | "cloned");
                setAudio(null);
                setResult(null);
              }}
              disabled={busy}
            >
              <option value="standard">Standard Telugu voice</option>
              <option value="cloned">My recorded voice</option>
            </select>
          </label>
          {standard && (
            <p className="muted">
              Uses{" "}
              {capabilities?.standard_tts?.label || "a built-in Telugu voice"}.
              No recording is needed.
            </p>
          )}
          {!standard && capabilities?.tts.experimental_cross_language && (
            <label>
              Reference recording language
              <select
                value={referenceLanguage}
                onChange={(event) => setReferenceLanguage(event.target.value)}
                disabled={busy}
              >
                {[
                  ...new Set([
                    language,
                    ...(voice?.supported_reference_languages || []),
                  ]),
                ].map((code) => (
                  <option key={code} value={code}>
                    {code}
                  </option>
                ))}
              </select>
              <span className="muted">
                A different reference language uses the experimental
                cross-language worker. Voice identity remains unvalidated.
              </span>
            </label>
          )}
          <label>
            Text to speak
            <textarea
              className="speech-text"
              lang={language}
              value={text}
              onChange={(event) => setText(event.target.value)}
              required
              maxLength={1200}
            />
          </label>
          {standard ? (
            <details>
              <summary>Delivery options</summary>
              <label>
                Speaking style
                <select
                  value={delivery}
                  onChange={(event) => setDelivery(event.target.value)}
                  disabled={busy}
                >
                  <option value="calm">Calm — softer, measured pace</option>
                  <option value="natural">Natural — original delivery</option>
                </select>
              </label>
              <p className="muted">
                Calm adds breathing space between sentences. It preserves your
                words.
              </p>
            </details>
          ) : (
            <details>
              <summary>Delivery options</summary>
              <label>
                Reference style
                <select
                  value={style}
                  onChange={(event) => setStyle(event.target.value)}
                >
                  {[
                    "neutral",
                    "calm",
                    "friendly",
                    "empathetic",
                    "questioning",
                    "informative",
                  ].map((item) => (
                    <option key={item}>{item}</option>
                  ))}
                </select>
              </label>
            </details>
          )}
          <div className="button-row">
            <button
              className="primary"
              disabled={busy || !!reason || !text.trim()}
              aria-describedby="speech-help"
            >
              <Volume2 size={17} aria-hidden="true" />
              {busy ? "Generating…" : "Generate speech"}
            </button>
          </div>
          {reason && (
            <p id="speech-help" className="muted">
              {reason}
            </p>
          )}
        </form>
        {(standard
          ? !capabilities?.standard_tts?.configured
          : !capabilities?.tts.configured) && (
          <button className="text-button" onClick={onSettings}>
            Set up the speech engine
          </button>
        )}
      </section>
      <section className="panel">
        <h2>Listen</h2>
        <AudioPreview blob={audio} />
        {audio ? (
          <>
            <button
              className="secondary"
              onClick={() =>
                void run(() =>
                  Promise.resolve(
                    downloadBlob(
                      audio,
                      standard ? "standard-telugu.wav" : "speech.wav",
                    ),
                  ),
                )
              }
            >
              <Download size={16} aria-hidden="true" />
              Download audio
            </button>
            <p className="muted">
              {standard
                ? `Standard voice · ${capabilities?.standard_tts?.label || "తెలుగు"}`
                : "Generated from your recorded voice"}
            </p>
            {result && (
              <details>
                <summary>Generation details</summary>
                <p>{result.model_version}</p>
                <p>{result.timings_ms.tts} ms</p>
              </details>
            )}
          </>
        ) : (
          <div className="recording-empty">
            <Volume2 size={28} aria-hidden="true" />
            <p>Your generated audio will appear here.</p>
          </div>
        )}
      </section>
    </div>
  );
}
