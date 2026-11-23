import { useEffect, useRef, useState } from "react";
import { MessageSquareText } from "lucide-react";
import { Api, type MoodResult } from "./api";
import { Recorder } from "./Recorder";

export function ReasoningPreview({
  api,
  language,
  onError,
  piperVoices,
}: {
  api: Api;
  language: string;
  onError: (error: string) => void;
  piperVoices?: { id: string; name: string }[];
}) {
  const [text, setText] = useState(""),
    [reply, setReply] = useState(""),
    [busy, setBusy] = useState(false),
    [mood, setMood] = useState("auto"),
    [voice, setVoice] = useState(
      piperVoices?.find((option) => option.id === "padmavathi")?.id ??
        piperVoices?.[0]?.id,
    ),
    [audioUrl, setAudioUrl] = useState(""),
    [sentiment, setSentiment] = useState<MoodResult | null>(null),
    [elapsed, setElapsed] = useState<number | null>(null);
  const request = useRef<AbortController | null>(null);
  useEffect(() => () => request.current?.abort(), []);
  useEffect(() => {
    if (!audioUrl) return;
    return () => URL.revokeObjectURL(audioUrl);
  }, [audioUrl]);
  async function run(input: string | Blob) {
    request.current?.abort();
    const controller = new AbortController();
    request.current = controller;
    const started = performance.now();
    setAudioUrl("");
    setElapsed(null);
    setBusy(true);
    onError("");
    setReply("");
    setSentiment(null);
    try {
      let transcript = typeof input === "string" ? input : "";
      if (input instanceof Blob) {
        const form = new FormData();
        form.append("file", input, "turn");
        form.append("language_code", language);
        if (piperVoices) form.append("quick", "true");
        const result = await api.request<{ text: string; message?: string }>(
          "/v1/stt/transcribe",
          "POST",
          form,
          controller.signal,
        );
        if (!result.text.trim())
          throw new Error(
            result.message ||
              "No speech was recognized. Check the microphone input and try again.",
          );
        transcript = result.text;
        setText(transcript);
      }
      const result = await api.request<{
        reply: string;
        timings_ms: { llm: number };
        input_sentiment: MoodResult;
      }>(
        "/v1/llm/respond",
        "POST",
        {
          text: transcript,
          language_code: language,
          mood,
          spoken_reply: !!piperVoices,
        },
        controller.signal,
      );
      if (controller.signal.aborted) return;
      setReply(result.reply);
      setElapsed(result.timings_ms.llm);
      setSentiment(result.input_sentiment);
      if (piperVoices) {
        const blob = await api.blob(
          "/v1/tts/standard",
          "POST",
          {
            text: result.reply,
            language_code: language,
            voice,
            mood: result.input_sentiment.selected_mood,
          },
          undefined,
          controller.signal,
        );
        if (controller.signal.aborted) return;
        setElapsed(performance.now() - started);
        setAudioUrl(URL.createObjectURL(blob));
      }
    } catch (error) {
      if (!controller.signal.aborted)
        onError(
          error instanceof Error ? error.message : "Assistant turn failed",
        );
    } finally {
      if (!controller.signal.aborted) setBusy(false);
    }
  }
  return (
    <section className="panel preview-panel">
      <div className="panel-title">
        <MessageSquareText size={22} aria-hidden="true" />
        <h2>Ask a question</h2>
        <span className="badge">
          {piperVoices ? "Piper voice" : "Text reply"}
        </span>
      </div>
      <p>
        {piperVoices
          ? "Type or record in Telugu to hear a spoken reply."
          : "Type or record in the selected language. The assistant replies in text."}
      </p>
      <Recorder
        disabled={busy}
        onError={onError}
        onAudio={(blob) => void run(blob)}
      />
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void run(text);
        }}
      >
        <label>
          Message
          <textarea
            lang={language}
            maxLength={1200}
            required
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="Type a message or record a short audio clip"
            disabled={busy}
          />
        </label>
        {piperVoices && (
          <label>
            Speaking voice
            <select
              value={voice}
              onChange={(e) => setVoice(e.target.value)}
              disabled={busy}
            >
              {piperVoices.map((option) => (
                <option key={option.id} value={option.id}>
                  {option.name}
                </option>
              ))}
            </select>
          </label>
        )}
        <label>
          Reply tone
          <select
            value={mood}
            onChange={(e) => setMood(e.target.value)}
            disabled={busy}
          >
            <option value="auto">
              {piperVoices
                ? "Auto — use context and emotion"
                : "Auto — follow text sentiment"}
            </option>
            <option value="calm">Calm</option>
            <option value="warm">Warm</option>
            <option value="empathetic">Gentle and empathetic</option>
            {piperVoices && (
              <>
                <option value="happy">Happy</option>
                <option value="excited">Excited</option>
                <option value="sad">Sad</option>
                <option value="angry">Angry</option>
              </>
            )}
            <option value="off">Default</option>
          </select>
        </label>
        <button className="secondary" disabled={busy || !text.trim()}>
          {busy ? "Thinking…" : "Send message"}
        </button>
      </form>
      {reply && (
        <div className="assistant-message" aria-live="polite">
          <small>
            {piperVoices
              ? "SYNTHETIC ASSISTANT"
              : "SYNTHETIC ASSISTANT · TEXT PREVIEW"}
          </small>
          {audioUrl && (
            <audio
              src={audioUrl}
              controls
              autoPlay
              aria-label="Play assistant reply"
            />
          )}
          <p lang={language}>{reply}</p>
          {sentiment && sentiment.status !== "off" && (
            <p className="muted">
              Reply tone: {sentiment.selected_mood}
              {sentiment.status !== "manual"
                ? sentiment.emotion
                  ? ` · Detected in your message: ${sentiment.emotion}`
                  : ` · Text sentiment: ${sentiment.sentiment}`
                : ""}
              {sentiment.status === "unavailable"
                ? " · Analysis unavailable; calm tone used."
                : ""}
            </p>
          )}
          <span className="muted">
            {elapsed !== null && (!piperVoices || audioUrl)
              ? `${(elapsed / 1000).toFixed(2)} s ${piperVoices ? "to audio ready" : "to text reply"}`
              : ""}
          </span>
        </div>
      )}
    </section>
  );
}
