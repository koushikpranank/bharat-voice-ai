import { useState } from "react";
import { MessageSquareText } from "lucide-react";
import { Api } from "./api";
import { Recorder } from "./Recorder";

export function ReasoningPreview({
  token,
  language,
  onError,
}: {
  token: string;
  language: string;
  onError: (error: string) => void;
}) {
  const [text, setText] = useState(""),
    [reply, setReply] = useState(""),
    [busy, setBusy] = useState(false),
    [elapsed, setElapsed] = useState<number | null>(null);
  async function run(input: string | Blob) {
    setBusy(true);
    onError("");
    setReply("");
    const api = new Api(token);
    try {
      let transcript = typeof input === "string" ? input : "";
      if (input instanceof Blob) {
        const form = new FormData();
        form.append("file", input, "turn");
        form.append("language_code", language);
        const result = await api.request<{ text: string }>(
          "/v1/stt/transcribe",
          "POST",
          form,
        );
        transcript = result.text;
        setText(transcript);
      }
      const result = await api.request<{
        reply: string;
        timings_ms: { llm: number };
      }>("/v1/llm/respond", "POST", {
        text: transcript,
        language_code: language,
      });
      setReply(result.reply);
      setElapsed(result.timings_ms.llm);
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
        <h2>Try speech & text first</h2>
        <span className="badge">No voice clone used</span>
      </div>
      <p>
        Test recognition and a single-turn reply before your voice is activated.
        Uses the input language selected below. This preview produces text only.
      </p>
      <Recorder
        disabled={busy || !token}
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
          Preview message
          <textarea
            lang={language}
            maxLength={1200}
            required
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="Type a message or record a short audio clip"
          />
        </label>
        <button className="secondary" disabled={busy || !token || !text.trim()}>
          {busy ? "Processing…" : "Get text reply"}
        </button>
      </form>
      {reply && (
        <div className="assistant-message" aria-live="polite">
          <small>SYNTHETIC ASSISTANT · TEXT PREVIEW</small>
          <p lang={language}>{reply}</p>
          <span className="muted">
            LLM {elapsed} ms · language quality unvalidated
          </span>
        </div>
      )}
    </section>
  );
}
