import { useState } from "react";
import { Download, Volume2 } from "lucide-react";
import {
  Api,
  type Capabilities,
  type Generation,
  type MoodResult,
  type Voice,
} from "./api";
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
// The first notch keeps Piper's original rate or pauses.
const originalRate = 90;
const originalPause = 50;
const pacingPresets = {
  original: {
    label: "Original voice delivery",
    values: {
      target_wpm: originalRate,
      pause_ms: originalPause,
      gain_db: 0,
      bass_db: 0,
      clarity_db: 0,
      fillers: 0,
    },
  },
  casual: {
    label: "Casual conversation · 120–150 WPM",
    values: {
      target_wpm: 135,
      pause_ms: 150,
      gain_db: 0,
      bass_db: 0,
      clarity_db: 1,
      fillers: 1,
    },
  },
  news: {
    label: "News & podcasts · 110–130 WPM",
    values: {
      target_wpm: 120,
      pause_ms: 190,
      gain_db: 0,
      bass_db: 0,
      clarity_db: 2,
      fillers: 0,
    },
  },
  storytelling: {
    label: "Audiobooks & storytelling · 100–120 WPM",
    values: {
      target_wpm: 110,
      pause_ms: 320,
      gain_db: 0,
      bass_db: 1,
      clarity_db: 1,
      fillers: 0,
    },
  },
  dialogue: {
    label: "Movie dialogue & debates · 150–180+ WPM",
    values: {
      target_wpm: 165,
      pause_ms: 100,
      gain_db: 0,
      bass_db: 0,
      clarity_db: 2,
      fillers: 1,
    },
  },
};

const tuningSliders = [
  {
    key: "target_wpm",
    label: "Speaking rate",
    min: originalRate,
    max: 195,
    step: 5,
    unit: "WPM",
  },
  {
    key: "pause_ms",
    label: "Sentence pause",
    min: originalPause,
    max: 500,
    step: 10,
    unit: "ms",
  },
  { key: "gain_db", label: "Volume", min: -12, max: 6, step: 1, unit: "dB" },
  { key: "bass_db", label: "Bass", min: -6, max: 6, step: 1, unit: "dB" },
  { key: "clarity_db", label: "Clarity", min: -6, max: 6, step: 1, unit: "dB" },
  { key: "fillers", label: "Fillers", min: 0, max: 2, step: 1, unit: "" },
] as const;
const fillerLabels = ["Off", "Subtle", "Occasional"];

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
    [pronunciationText, setPronunciationText] = useState(""),
    [style, setStyle] = useState("neutral"),
    [delivery, setDelivery] = useState("calm"),
    [standardVoice, setStandardVoice] = useState<string | null>(null),
    [pacingPreset, setPacingPreset] =
      useState<keyof typeof pacingPresets>("original"),
    [tuning, setTuning] = useState(pacingPresets.original.values),
    [pace, setPace] = useState<number | null>(null),
    [generatedVoice, setGeneratedVoice] = useState<string | null>(null),
    [tone, setTone] = useState("deep_clear"),
    [audioStats, setAudioStats] = useState<{
      duration: string;
      wpm: string;
      fillers: number;
    } | null>(null),
    [mood, setMood] = useState("auto"),
    [moodResult, setMoodResult] = useState<MoodResult | null>(null),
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
  const standardVoices = capabilities?.standard_tts?.voices || [];
  const selectedVoiceId =
    standardVoice || capabilities?.standard_tts?.default_voice || "venkatesh";
  const selectedVoice = standardVoices.find(
    (item) => item.id === selectedVoiceId,
  );
  const selectedLabel =
    selectedVoice?.label || capabilities?.standard_tts?.label || "తెలుగు";
  const generatedLabel =
    standardVoices.find((item) => item.id === generatedVoice)?.label ||
    selectedLabel;
  const reason = standard
    ? language !== "te-IN"
      ? "The standard voice supports Telugu. Choose Telugu above."
      : !["admin", "operator"].includes(role)
        ? "Your workspace role cannot generate speech."
        : !(selectedVoice?.configured ?? capabilities?.standard_tts?.configured)
          ? "Install this local voice from Settings. Other installed voices are still available."
          : null
    : capabilities?.tts.languages &&
        !capabilities.tts.languages.includes(language)
      ? "The connected reference-voice model supports Telugu. Choose Telugu above."
      : cloneReason;
  async function generate() {
    if (reason) throw new Error(reason);
    setAudio(null);
    setResult(null);
    setMoodResult(null);
    setAudioStats(null);
    setGeneratedVoice(null);
    if (standard) {
      const pronunciations = pronunciationText
        .split(/\r?\n/)
        .filter((line) => line.trim())
        .map((line) => {
          const [word, sayAs, extra] = line
            .split("=")
            .map((part) => part.trim());
          if (!word || !sayAs || extra !== undefined)
            throw new Error(
              "Enter one pronunciation per line as word = spoken spelling.",
            );
          return { word, say_as: sayAs };
        });
      const { target_wpm, pause_ms, ...effects } = tuning;
      const overrides = {
        ...effects,
        ...(target_wpm !== originalRate ? { target_wpm } : {}),
        ...(pause_ms !== originalPause ? { pause_ms } : {}),
      };
      const hasOverrides = Object.values(overrides).some(
        (value) => value !== 0,
      );
      setAudio(
        await api.blob(
          "/v1/tts/standard",
          "POST",
          {
            text,
            language_code: language,
            delivery,
            mood,
            ...(hasOverrides ? { tuning: overrides } : {}),
            ...(pace !== null ? { pace } : {}),
            ...(pronunciations.length ? { pronunciations } : {}),
            tone,
            voice: selectedVoiceId,
          },
          (headers) => {
            setGeneratedVoice(
              headers.get("X-Standard-Voice") || selectedVoiceId,
            );
            setAudioStats({
              duration: headers.get("X-Audio-Duration-Seconds") || "",
              wpm: headers.get("X-Audio-WPM") || "",
              fillers: Number(headers.get("X-Filler-Count") || 0),
            });
            setMoodResult({
              sentiment: headers.get("X-Text-Sentiment") || "uncertain",
              emotion: headers.get("X-Text-Emotion") || undefined,
              sentence_delivery:
                headers.get("X-Sentence-Delivery") || undefined,
              status: headers.get("X-Sentiment-Status") || "unavailable",
              selected_mood: headers.get("X-Delivery-Profile") || delivery,
              delivery_applied: true,
            });
          },
        ),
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
        mood,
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
    setMoodResult(generated.mood || null);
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
                setMood("auto");
              }}
              disabled={busy}
            >
              <option value="standard">Telugu & English voices</option>
              <option value="cloned">My recorded voice — experimental</option>
            </select>
          </label>
          {standard && standardVoices.length > 0 && (
            <label>
              Speaking voice
              <select
                value={selectedVoiceId}
                disabled={busy}
                onChange={(event) => {
                  const next = standardVoices.find(
                    (item) => item.id === event.target.value,
                  );
                  setStandardVoice(event.target.value);
                  setTone(next?.default_tone || "deep_clear");
                  setPace(null);
                  setAudio(null);
                  setResult(null);
                  setAudioStats(null);
                  setMoodResult(null);
                  setGeneratedVoice(null);
                }}
              >
                {standardVoices.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.name} —{" "}
                    {item.presentation === "female"
                      ? "soft female"
                      : "clear male"}
                    {!item.configured ? " (not installed)" : ""}
                  </option>
                ))}
              </select>
              <span className="muted">{selectedVoice?.description}</span>
            </label>
          )}
          {standard && (
            <p className="muted">
              Uses {selectedLabel}. No recording is needed.
            </p>
          )}
          {!standard && capabilities?.tts.backend === "f5_openbible_telugu" && (
            <p className="muted">
              Uses your complete 3–10 second Telugu recording and its saved
              transcript. Check the generated words and voice likeness: this
              model has not passed voice-quality review.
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
              disabled={busy}
            />
          </label>
          {standard && (
            <details>
              <summary>Pronunciation</summary>
              <label>
                Word = spoken spelling
                <textarea
                  value={pronunciationText}
                  onChange={(event) => setPronunciationText(event.target.value)}
                  placeholder="UPI = U P I"
                  maxLength={2400}
                  disabled={busy}
                />
              </label>
              <p className="muted">
                Mix Telugu and English in the script. Enter one pronunciation
                per line for names, abbreviations, or Telugu words that need a
                correction.
              </p>
            </details>
          )}
          <label>
            Mood and delivery
            <select
              value={mood}
              onChange={(event) => setMood(event.target.value)}
              disabled={busy}
            >
              <option value="auto">
                {standard
                  ? "Auto — use context and emotion"
                  : "Auto — follow text sentiment"}
              </option>
              <option value="calm">Calm</option>
              <option value="warm">Warm</option>
              <option value="empathetic">Gentle and empathetic</option>
              {standard && (
                <>
                  <option value="happy">Happy</option>
                  <option value="excited">Excited</option>
                  <option value="sad">Sad</option>
                  <option value="angry">Angry</option>
                </>
              )}
              <option value="off">Use delivery options below</option>
            </select>
            <span className="muted">
              Auto suggests delivery from the words. You can choose a different
              style.
            </span>
          </label>
          {standard ? (
            <details className="audio-tuning" open>
              <summary>Audio tuning</summary>
              <label>
                Pacing context
                <select
                  value={pacingPreset}
                  onChange={(event) => {
                    const preset = event.target
                      .value as keyof typeof pacingPresets;
                    setPacingPreset(preset);
                    setTuning(pacingPresets[preset].values);
                  }}
                  disabled={busy}
                >
                  {Object.entries(pacingPresets).map(([key, preset]) => (
                    <option key={key} value={key}>
                      {preset.label}
                    </option>
                  ))}
                </select>
              </label>
              <div className="tuning-sliders">
                {tuningSliders.map(({ key, label, min, max, step, unit }) => {
                  const value = tuning[key];
                  const display =
                    key === "fillers"
                      ? fillerLabels[value]
                      : (key === "target_wpm" && value === originalRate) ||
                          (key === "pause_ms" && value === originalPause)
                        ? "Original"
                        : `${value} ${unit}`;
                  return (
                    <label key={key}>
                      <span className="slider-header">
                        {label}
                        <span aria-hidden="true">{display}</span>
                      </span>
                      <input
                        type="range"
                        min={min}
                        max={max}
                        step={step}
                        value={value}
                        aria-valuetext={display}
                        onChange={(event) =>
                          setTuning({
                            ...tuning,
                            [key]: Number(event.target.value),
                          })
                        }
                        disabled={busy}
                      />
                    </label>
                  );
                })}
              </div>
              <button
                type="button"
                className="text-button"
                onClick={() => setTuning(pacingPresets[pacingPreset].values)}
                disabled={busy}
              >
                Reset preset
              </button>
              <label>
                Voice pace
                <select
                  value={pace ?? ""}
                  onChange={(event) =>
                    setPace(
                      event.target.value ? Number(event.target.value) : null,
                    )
                  }
                  disabled={busy}
                >
                  <option value="">Voice default</option>
                  <option value={1.4}>Brisk — faster and clear</option>
                  <option value={1.15}>Balanced</option>
                  <option value={1}>Measured</option>
                </select>
              </label>
              <label>
                Tone
                <select
                  value={tone}
                  onChange={(event) => setTone(event.target.value)}
                  disabled={busy}
                >
                  <option value="deep_clear">Clear and balanced</option>
                  <option value="original">Original tone</option>
                </select>
              </label>
              <label>
                Speaking style
                <select
                  value={delivery}
                  onChange={(event) => setDelivery(event.target.value)}
                  disabled={busy}
                >
                  <option value="calm">Calm — soft, concise pauses</option>
                  <option value="natural">Natural — original delivery</option>
                </select>
              </label>
              <p className="muted">
                Original keeps the voice’s own rate and pauses. Move a slider to
                override it. The preview shows the measured rate.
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
        {audio && moodResult && moodResult.status !== "off" && (
          <div role="status" className="notice">
            <p>
              Delivery: {moodResult.selected_mood}
              {moodResult.emotion
                ? ` · Text emotion: ${moodResult.emotion}`
                : moodResult.status !== "manual"
                  ? ` · Text sentiment: ${moodResult.sentiment}`
                  : ""}
            </p>
            {moodResult.selected_mood === "varied" &&
              moodResult.sentence_delivery && (
                <p>Sentence delivery: {moodResult.sentence_delivery}</p>
              )}
            <p className="muted">
              {moodResult.status === "manual"
                ? "You selected this delivery. "
                : moodResult.status === "unavailable"
                  ? "Text analysis was unavailable; calm delivery was used. "
                  : moodResult.status === "uncertain"
                    ? "The wording was uncertain; calm delivery was used. "
                    : ""}
              {standard
                ? "Delivery applies small changes in loudness and tone."
                : moodResult.delivery_applied
                  ? "A matching reference style was selected."
                  : "A neutral reference was used; an emotional voice change is not available for this recording."}
            </p>
          </div>
        )}
        {audio ? (
          <>
            <button
              className="secondary"
              onClick={() =>
                void run(() =>
                  Promise.resolve(
                    downloadBlob(
                      audio,
                      standard
                        ? `telugu-${generatedVoice || selectedVoiceId}.wav`
                        : "speech.wav",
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
                ? `Standard voice · ${generatedLabel}`
                : "Generated using your recording · voice similarity needs a listening check"}
              {standard && audioStats?.duration
                ? ` · ${Number(audioStats.duration).toFixed(2)} seconds`
                : ""}
              {standard && audioStats?.wpm ? ` · ${audioStats.wpm} WPM` : ""}
              {standard && audioStats?.fillers
                ? ` · ${audioStats.fillers} filler${audioStats.fillers === 1 ? "" : "s"} added`
                : ""}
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
