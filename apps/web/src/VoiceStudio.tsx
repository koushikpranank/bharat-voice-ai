import { useEffect, useMemo, useState } from "react";
import { AudioLines, Check, Download, Trash2, Volume2 } from "lucide-react";
import { Api, type Voice } from "./api";
import { AudioPreview, Recorder } from "./Recorder";
import { downloadFile, type RunAction } from "./StudioFields";
import {
  RecordingTranscriber,
  type TranscriptionStatus,
} from "./recordingTranscriber";

export function VoiceStudio({
  api,
  voice,
  role,
  language,
  busy,
  run,
  refresh,
  onError,
  onNotice,
  onTry,
}: {
  api: Api;
  voice: Voice | undefined;
  role: string;
  language: string;
  busy: boolean;
  run: RunAction;
  refresh: () => Promise<void>;
  onError: (message: string) => void;
  onNotice: (message: string) => void;
  onTry: () => void;
}) {
  const [authorized, setAuthorized] = useState(false),
    [audio, setAudio] = useState<Blob | null>(null);
  const [preview, setPreview] = useState<Blob | null>(null),
    [transcript, setTranscript] = useState(""),
    [spellingHints, setSpellingHints] = useState(""),
    [style, setStyle] = useState("neutral");
  const [transcriptionStatus, setTranscriptionStatus] =
    useState<TranscriptionStatus>("idle");
  const [transcriptionError, setTranscriptionError] = useState("");
  const transcriber = useMemo(
    () =>
      new RecordingTranscriber(api, {
        text: setTranscript,
        status: setTranscriptionStatus,
        error: setTranscriptionError,
      }),
    [api],
  );
  useEffect(() => () => transcriber.cancel(), [transcriber]);
  const transcribing = transcriptionStatus === "transcribing";
  const canEdit = ["admin", "enroller"].includes(role),
    permitted = voice?.consent.status === "verified";
  if (!voice)
    return (
      <section className="empty-state">
        <AudioLines size={36} aria-hidden="true" />
        <h2>Add your first voice</h2>
        <p>Create a voice, then record or upload a clear sample.</p>
      </section>
    );
  const withdrawn = voice.status === "revoked";
  async function confirmPermission() {
    await api.request(`/v1/voices/${voice!.id}/permission`, "POST", {
      speaker_authorized: authorized,
    });
    await refresh();
    onNotice("You can now add a recording.");
  }
  async function saveRecording() {
    if (transcribing)
      throw new Error("Please wait for the transcript to finish.");
    if (!audio || !transcript.trim())
      throw new Error("Add audio and its exact words first.");
    const form = new FormData();
    form.append("file", audio, "recording");
    form.append("transcript", transcript.trim());
    form.append("transcript_verified", "true");
    form.append("language_code", language);
    form.append("style", style);
    const saved = await api.request<{ id: string }>(
      `/v1/voices/${voice!.id}/recordings`,
      "POST",
      form,
    );
    const analyzed = await api.request<Voice>(
      `/v1/voices/${voice!.id}/analyze`,
      "POST",
    );
    await refresh();
    const record = analyzed.recordings.find((item) => item.id === saved.id);
    if (record?.qc_status !== "approved") {
      throw new Error(
        "This recording needs another take. Use a clear, unclipped sample of at least 3 seconds.",
      );
    }
    setAudio(null);
    setTranscript("");
    setTranscriptionStatus("idle");
    setTranscriptionError("");
    onNotice("Voice saved. You can try it in the playground.");
  }
  return (
    <div className="studio-grid">
      <section className="panel">
        <div className="section-title">
          <h2>Add a recording</h2>
          <span
            className={`badge ${voice.status === "active" ? "success" : ""}`}
          >
            {voice.status === "active"
              ? "Ready"
              : withdrawn
                ? "Disabled"
                : "Getting started"}
          </span>
        </div>
        {withdrawn ? (
          <p className="notice">
            Permission for this voice was withdrawn. Create a new voice to start
            again.
          </p>
        ) : !permitted ? (
          <div className="permission-inline">
            <label className="check-label">
              <input
                type="checkbox"
                checked={authorized}
                onChange={(event) => setAuthorized(event.target.checked)}
                disabled={!canEdit}
              />
              <span>
                This is my voice, or the speaker has authorized me to use it
                internally.
              </span>
            </label>
            <button
              className="secondary"
              disabled={busy || !authorized || !canEdit}
              onClick={() => void run(confirmPermission)}
            >
              Continue
            </button>
          </div>
        ) : (
          <p className="muted">
            Record 8–15 seconds in the selected language. Transcription keeps
            the spoken language without translation.
          </p>
        )}
        <Recorder
          disabled={busy || transcribing || !permitted || !canEdit || withdrawn}
          onError={onError}
          onStart={() => {
            transcriber.cancel();
            setAudio(null);
            setTranscript("");
            setTranscriptionStatus("idle");
            setTranscriptionError("");
          }}
          onAudio={(blob) => {
            setAudio(blob);
            void transcriber.transcribe(blob, language, spellingHints);
          }}
        />
        <AudioPreview blob={audio} />
        <form
          onSubmit={(event) => {
            event.preventDefault();
            void run(saveRecording);
          }}
        >
          <label>
            Transcript
            <textarea
              lang={language}
              value={transcript}
              onChange={(event) => {
                transcriber.cancel();
                setTranscript(event.target.value);
                setTranscriptionStatus("idle");
                setTranscriptionError("");
              }}
              aria-busy={transcribing}
              aria-describedby="transcription-status"
              required
              maxLength={4000}
              placeholder={
                transcribing
                  ? "Transcribing your recording…"
                  : "Your recording will be transcribed automatically. You can edit the text here."
              }
            />
          </label>
          <p
            className="muted"
            id="transcription-status"
            role="status"
            aria-live="polite"
          >
            {transcribing
              ? "Transcribing your recording…"
              : transcriptionStatus === "ready"
                ? "Original-language transcript ready. Check names and words before saving."
                : transcriptionStatus === "error"
                  ? "You can retry transcription or type the words manually."
                  : "Text fills in automatically after recording or uploading. You can correct it before saving."}
          </p>
          {transcriptionError && (
            <p className="destructive" role="alert">
              {transcriptionError}
            </p>
          )}
          {audio && (
            <button
              type="button"
              className="text-button"
              disabled={busy || transcribing}
              onClick={() =>
                void transcriber.transcribe(audio, language, spellingHints)
              }
            >
              {transcriptionStatus === "error"
                ? "Retry transcription"
                : "Transcribe again"}
            </button>
          )}
          <details>
            <summary>Recording options</summary>
            <label>
              Words and names (optional)
              <input
                value={spellingHints}
                onChange={(event) => setSpellingHints(event.target.value)}
                disabled={transcribing}
                maxLength={500}
                placeholder="Correct spellings of names or technical terms"
                aria-describedby="spelling-hints-help"
              />
            </label>
            <p className="muted" id="spelling-hints-help">
              Use the original script. These guide recognition; they do not
              replace spoken words. Add hints, then choose Transcribe again.
            </p>
            <label>
              Delivery style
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
              disabled={
                busy ||
                transcribing ||
                !audio ||
                !transcript.trim() ||
                !permitted ||
                !canEdit ||
                withdrawn
              }
            >
              <Check size={17} aria-hidden="true" />
              {busy ? "Saving…" : "Save voice"}
            </button>
          </div>
        </form>
      </section>
      <section className="panel">
        <div className="section-title">
          <h2>Saved recordings</h2>
          <span className="muted">{voice.recordings.length}</span>
        </div>
        {!voice.recordings.length ? (
          <div className="recording-empty">
            <AudioLines size={28} aria-hidden="true" />
            <p>Your recordings will appear here.</p>
          </div>
        ) : (
          voice.recordings.map((recording) => (
            <article key={recording.id} className="recording-item">
              <div className="section-title">
                <strong>
                  {recording.language_code} · {recording.style}
                </strong>
                <span
                  className={`badge ${recording.qc_status === "approved" ? "success" : ""}`}
                >
                  {recording.qc_status === "approved"
                    ? "Ready"
                    : recording.qc_status === "rejected"
                      ? "Needs another take"
                      : "Not checked"}
                </span>
              </div>
              <p lang={recording.language_code}>{recording.transcript}</p>
              <div className="section-title">
                <small>
                  {(recording.duration_ms / 1000).toFixed(1)} seconds
                </small>
                <button
                  className="text-button"
                  onClick={() =>
                    void run(async () =>
                      setPreview(
                        await api.blob(
                          `/v1/voices/${voice.id}/recordings/${recording.id}/audio`,
                        ),
                      ),
                    )
                  }
                >
                  <Volume2 size={16} aria-hidden="true" />
                  Listen
                </button>
              </div>
              <details>
                <summary>Audio details</summary>
                <pre>{JSON.stringify(recording.features, null, 2)}</pre>
              </details>
            </article>
          ))
        )}
        <AudioPreview blob={preview} />
        {!!voice.recordings.some(
          (recording) => recording.qc_status === "pending",
        ) && (
          <button
            className="secondary"
            disabled={busy || !canEdit || !permitted}
            onClick={() =>
              void run(async () => {
                await api.request(`/v1/voices/${voice.id}/analyze`, "POST");
                await refresh();
                onNotice("Recordings checked.");
              })
            }
          >
            Check saved recordings
          </button>
        )}
        {voice.status === "active" && (
          <button className="secondary full" onClick={onTry}>
            Try this voice
          </button>
        )}
        {canEdit && (
          <details className="manage-voice">
            <summary>Manage voice</summary>
            <button
              className="text-button"
              disabled={busy}
              onClick={() =>
                void run(() =>
                  downloadFile(
                    api,
                    `/v1/voices/${voice.id}/export`,
                    "voice-export.zip",
                  ),
                )
              }
            >
              <Download size={16} aria-hidden="true" />
              Export voice
            </button>
            <button
              className="text-button destructive"
              disabled={busy || withdrawn}
              onClick={() => {
                if (
                  window.confirm(
                    "Disable this voice and permanently remove its stored audio?",
                  )
                )
                  void run(async () => {
                    await api.request(`/v1/voices/${voice.id}/revoke`, "POST");
                    await refresh();
                  });
              }}
            >
              Disable & remove audio
            </button>
            <button
              className="text-button destructive"
              disabled={busy}
              onClick={() => {
                if (
                  window.confirm(
                    "Permanently delete this voice and all its recordings?",
                  )
                )
                  void run(async () => {
                    await api.request(`/v1/voices/${voice.id}`, "DELETE");
                    await refresh();
                  });
              }}
            >
              <Trash2 size={16} aria-hidden="true" />
              Delete voice
            </button>
          </details>
        )}
      </section>
    </div>
  );
}
