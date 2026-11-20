import { useState } from "react";
import { MessageSquareText } from "lucide-react";
import { Api, type MoodResult } from "./api";
import { Recorder } from "./Recorder";

export function ReasoningPreview({
  api,
  language,
  onError,
}: {
  api: Api;
  language: string;
  onError: (error: string) => void;
}) {
  const [text, setText] = useState(""),
    [reply, setReply] = useState(""),
    [busy, setBusy] = useState(false),
    [mood, setMood] = useState("auto"),
    [sentiment, setSentiment] = useState<MoodResult | null>(null),
    [elapsed, setElapsed] = useState<number | null>(null);
  async function run(input: string | Blob) {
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
        const result = await api.request<{ text: string; message?: string }>(
          "/v1/stt/transcribe",
          "POST",
          form,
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
      }>("/v1/llm/respond", "POST", {
        text: transcript,
        language_code: language,
        mood,
      });
      setReply(result.reply);
      setElapsed(result.timings_ms.llm);
      setSentiment(result.input_sentiment);
    } catch (error) {
      onError(error instanceof Error ? error.message : "Preview failed");
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="panel preview-panel">
      <div className="panel-title">
        <MessageSquareText size={22} aria-hidden="true" />
        <h2>Ask a question</h2>
        <span className="badge">Text reply</span>
      </div>
      <p>
        Type or record in the selected language. The assistant replies in text.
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
        <label>
          Reply tone
          <select
            value={mood}
            onChange={(e) => setMood(e.target.value)}
            disabled={busy}
          >
            <option value="auto">Auto — follow text sentiment</option>
            <option value="calm">Calm</option>
            <option value="warm">Warm</option>
            <option value="empathetic">Gentle and empathetic</option>
            <option value="off">Default</option>
          </select>
        </label>
        <button className="secondary" disabled={busy || !text.trim()}>
          {busy ? "Thinking…" : "Send message"}
        </button>
      </form>
      {reply && (
        <div className="assistant-message" aria-live="polite">
          <small>SYNTHETIC ASSISTANT · TEXT PREVIEW</small>
          <p lang={language}>{reply}</p>
          {sentiment && sentiment.status !== "off" && (
            <p className="muted">
              Reply tone: {sentiment.selected_mood} · Text sentiment:{" "}
              {sentiment.sentiment}
              {sentiment.status === "unavailable"
                ? " · Analysis unavailable; calm tone used."
                : ""}
            </p>
          )}
          <span className="muted">
            {(Number(elapsed) / 1000).toFixed(1)} seconds
          </span>
        </div>
      )}
    </section>
  );
}
