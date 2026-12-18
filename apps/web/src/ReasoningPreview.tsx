import { useEffect, useRef, useState } from "react";
import { MessageSquareText } from "lucide-react";
import { Api, type MoodResult } from "./api";
import { Recorder } from "./Recorder";
import { PhrasePlayer, readPhrases } from "./phrasePlayer";

export function ReasoningPreview({
  api,
  language,
  onError,
  piperVoices,
  progressive = false,
}: {
  api: Api;
  language: string;
  onError: (error: string) => void;
  piperVoices?: { id: string; name: string }[];
  progressive?: boolean;
}) {
  const [text, setText] = useState(""),
    [reply, setReply] = useState(""),
    [busy, setBusy] = useState(false),
    [mood, setMood] = useState("off"),
    [voice, setVoice] = useState(
      piperVoices?.find((option) => option.id === "srinivas")?.id ??
        piperVoices?.find((option) => option.id === "padmavathi")?.id ??
        piperVoices?.[0]?.id,
    ),
    [audioUrl, setAudioUrl] = useState(""),
    [sentiment, setSentiment] = useState<MoodResult | null>(null),
    [elapsed, setElapsed] = useState<number | null>(null);
  const bilingual = ["srinivas", "bhavana", "promotion_reference"].includes(
    voice || "",
  );
  const request = useRef<AbortController | null>(null);
  const phrasePlayer = useRef(new PhrasePlayer());
  const legacyPlayer = useRef<HTMLAudioElement>(null);
  const callId = useRef(crypto.randomUUID());
  const turnId = useRef(0);
  function stop() {
    request.current?.abort();
    phrasePlayer.current.stop();
    legacyPlayer.current?.pause();
    setBusy(false);
    if (turnId.current && bilingual && progressive)
      void api
        .request("/v1/tts/realtime/interrupt", "POST", {
          call_id: callId.current,
          turn_id: turnId.current,
        })
        .catch(() => {});
  }
  useEffect(
    () => () => {
      request.current?.abort();
      phrasePlayer.current.close();
    },
    [],
  );
  useEffect(() => {
    if (!audioUrl) return;
    return () => URL.revokeObjectURL(audioUrl);
  }, [audioUrl]);
  async function run(input: string | Blob) {
    stop();
    const currentTurn = ++turnId.current;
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
      if (bilingual && progressive) await phrasePlayer.current.ready();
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
      if (bilingual && progressive) {
        const response = await fetch("/v1/assistant/stream", {
          method: "POST",
          signal: controller.signal,
          headers: {
            "Content-Type": "application/json",
            ...(api.token ? { Authorization: `Bearer ${api.token}` } : {}),
          },
          body: JSON.stringify({
            call_id: callId.current,
            turn_id: currentTurn,
            text: transcript,
            language_code: language,
            mood,
            voice,
          }),
        });
        let first = true;
        await readPhrases(response, async (event) => {
          if (controller.signal.aborted) return;
          if (event.type === "error") {
            const busy = [
              "queue_full",
              "queue_deadline",
              "call_capacity",
              "overloaded",
            ].includes(event.code ?? "");
            throw new Error(
              busy
                ? "The voice service is busy. Please try again."
                : event.code === "phrase_budget"
                  ? "Try shorter sentences so the voice can finish clearly."
                  : "The voice service could not finish this reply. Please try again.",
            );
          }
          if (event.type === "text" && event.text) {
            setReply((previous) =>
              previous ? `${previous} ${event.text}` : event.text!,
            );
            setSentiment({
              sentiment: "uncertain",
              status: "reply_metadata",
              selected_mood: event.delivery ?? "calm",
            });
          }
          if (event.type === "done" && event.reply) setReply(event.reply);
          if (event.type === "audio" && event.audio_base64) {
            await phrasePlayer.current.append(event.audio_base64);
            if (first) {
              setElapsed(performance.now() - started);
              first = false;
            }
          }
        });
        return;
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
        setElapsed(null);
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
      if (!controller.signal.aborted) {
        phrasePlayer.current.stop();
        onError(
          error instanceof Error ? error.message : "Assistant turn failed",
        );
      }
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
          {piperVoices ? "Voice reply" : "Text reply"}
        </span>
      </div>
      <p>
        {piperVoices
          ? "Type or record in Telugu to hear a spoken reply."
          : "Type or record in the selected language. The assistant replies in text."}
      </p>
      <Recorder
        disabled={false}
        onStart={stop}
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
              onChange={(e) => {
                stop();
                setAudioUrl("");
                setElapsed(null);
                setVoice(e.target.value);
              }}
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
        {piperVoices && (
          <button className="secondary" type="button" onClick={stop}>
            Stop reply
          </button>
        )}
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
              ref={legacyPlayer}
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
              {sentiment.status !== "manual" &&
              sentiment.status !== "reply_metadata"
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
            {elapsed !== null && (!piperVoices || audioUrl || bilingual)
              ? `${(elapsed / 1000).toFixed(2)} s ${piperVoices ? "to first audio ready" : "to text reply"}`
              : ""}
          </span>
        </div>
      )}
    </section>
  );
}
