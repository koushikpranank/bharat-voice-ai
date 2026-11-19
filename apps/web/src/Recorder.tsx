import { useEffect, useRef, useState } from "react";
import { Mic, Square, Upload } from "lucide-react";

export function Recorder({
  onAudio,
  onError,
  onStart,
  disabled = false,
}: {
  onAudio: (blob: Blob) => void;
  onError: (message: string) => void;
  onStart?: () => void;
  disabled?: boolean;
}) {
  const [recording, setRecording] = useState(false),
    [seconds, setSeconds] = useState(0);
  const media = useRef<MediaRecorder | null>(null),
    stream = useRef<MediaStream | null>(null),
    timer = useRef<ReturnType<typeof setInterval> | null>(null);
  const handler = useRef(onAudio);
  handler.current = onAudio;
  function cleanup() {
    stream.current?.getTracks().forEach((t) => t.stop());
    if (timer.current) clearInterval(timer.current);
  }
  useEffect(
    () => () => {
      if (media.current?.state === "recording") {
        media.current.onstop = null;
        media.current.stop();
      }
      cleanup();
    },
    [],
  );
  async function start() {
    try {
      if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder)
        throw new Error(
          "Microphone recording requires localhost or HTTPS and a supported browser. You can upload audio instead.",
        );
      stream.current = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: false,
          channelCount: 1,
        },
      });
      const mime = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4"].find(
        (type) => MediaRecorder.isTypeSupported(type),
      );
      const rec = new MediaRecorder(
        stream.current,
        mime ? { mimeType: mime } : undefined,
      );
      media.current = rec;
      const chunks: Blob[] = [];
      rec.ondataavailable = (e) => {
        if (e.data.size) chunks.push(e.data);
      };
      rec.onstop = () => {
        cleanup();
        setRecording(false);
        handler.current(new Blob(chunks, { type: rec.mimeType }));
      };
      rec.onerror = () => {
        cleanup();
        setRecording(false);
        onError("Recording failed. Please try again or upload a file.");
      };
      onStart?.();
      rec.start();
      setRecording(true);
      setSeconds(0);
      let elapsed = 0;
      timer.current = setInterval(() => {
        elapsed++;
        setSeconds(elapsed);
        if (elapsed >= 30 && rec.state === "recording") rec.stop();
      }, 1000);
    } catch (error) {
      cleanup();
      onError(
        error instanceof Error ? error.message : "Microphone access failed",
      );
    }
  }
  return (
    <div className="recorder">
      <button
        type="button"
        className={recording ? "danger" : "primary"}
        disabled={disabled && !recording}
        onClick={() => (recording ? media.current?.stop() : void start())}
      >
        {recording ? (
          <Square size={17} aria-hidden="true" />
        ) : (
          <Mic size={17} aria-hidden="true" />
        )}
        {recording ? `Stop recording · ${seconds}s` : "Record microphone"}
      </button>
      <label className="upload-button">
        <Upload size={17} aria-hidden="true" />
        Upload audio
        <input
          type="file"
          accept="audio/*"
          disabled={disabled || recording}
          onChange={(event) => {
            const file = event.target.files?.[0];
            if (file) {
              if (file.size > 20 * 1024 * 1024) {
                onError("Audio must be smaller than 20 MB.");
                return;
              }
              onAudio(file);
            }
            event.target.value = "";
          }}
        />
      </label>
      <span className="muted">30 seconds maximum</span>
    </div>
  );
}

export function AudioPreview({ blob }: { blob: Blob | null }) {
  const [url, setUrl] = useState("");
  useEffect(() => {
    if (!blob) {
      setUrl("");
      return;
    }
    const next = URL.createObjectURL(blob);
    setUrl(next);
    return () => URL.revokeObjectURL(next);
  }, [blob]);
  return url ? (
    <audio aria-label="Recording preview" controls src={url} />
  ) : null;
}
