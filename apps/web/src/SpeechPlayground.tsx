import { useState } from "react";
import { Download, Volume2 } from "lucide-react";
import { Api, type Capabilities, type Generation, type Voice } from "./api";
import { AudioPreview } from "./Recorder";
import { downloadFile, type RunAction } from "./StudioFields";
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
    [audio, setAudio] = useState<Blob | null>(null),
    [result, setResult] = useState<Generation | null>(null);
  const reason = voiceActions({
    voice,
    role,
    language,
    style,
    ttsConfigured: capabilities?.tts.configured ?? false,
    internal: true,
  }).synthesisReason;
  async function generate() {
    if (reason) throw new Error(reason);
    const generated = await api.request<Generation>(
      "/v1/tts/synthesize",
      "POST",
      { voice_id: voice!.id, text, language_code: language, style },
    );
    setAudio(await api.blob(generated.audio_url));
    setResult(generated);
  }
  return (
    <div className="studio-grid">
      <section className="panel">
        <h2>What should your voice say?</h2>
        <form
          onSubmit={(event) => {
            event.preventDefault();
            void run(generate);
          }}
        >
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
        {!capabilities?.tts.configured && (
          <button className="text-button" onClick={onSettings}>
            Set up the speech engine
          </button>
        )}
      </section>
      <section className="panel">
        <h2>Listen</h2>
        <AudioPreview blob={audio} />
        {result ? (
          <>
            <button
              className="secondary"
              onClick={() =>
                void run(() =>
                  downloadFile(api, result.audio_url, "speech.wav"),
                )
              }
            >
              <Download size={16} aria-hidden="true" />
              Download audio
            </button>
            <details>
              <summary>Generation details</summary>
              <p>{result.model_version}</p>
              <p>{result.timings_ms.tts} ms</p>
            </details>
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
