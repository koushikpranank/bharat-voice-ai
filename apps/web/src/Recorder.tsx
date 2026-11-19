import { useEffect, useRef, useState } from "react";
import { Mic, Square, Upload } from "lucide-react";
import { preferredMicrophone, recordingIssue, sampleLevel } from "./microphone";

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
    [starting, setStarting] = useState(false),
    [seconds, setSeconds] = useState(0);
  const [inputs, setInputs] = useState<MediaDeviceInfo[]>([]),
    [deviceId, setDeviceId] = useState(""),
    [level, setLevel] = useState(0),
    [hasSignal, setHasSignal] = useState(false),
    [captureMessage, setCaptureMessage] = useState("");
  const media = useRef<MediaRecorder | null>(null),
    stream = useRef<MediaStream | null>(null),
    graph = useRef<AudioContext | null>(null);
  const clock = useRef<ReturnType<typeof setInterval> | null>(null),
    meter = useRef<ReturnType<typeof setInterval> | null>(null),
    autoStop = useRef<ReturnType<typeof setTimeout> | null>(null);
  const active = useRef(true),
    attempt = useRef(0),
    handler = useRef(onAudio);
  handler.current = onAudio;
  function cleanup() {
    if (clock.current) clearInterval(clock.current);
    if (meter.current) clearInterval(meter.current);
    if (autoStop.current) clearTimeout(autoStop.current);
    clock.current = meter.current = null;
    autoStop.current = null;
    stream.current?.getTracks().forEach((track) => {
      track.onended = null;
      track.stop();
    });
    stream.current = null;
    if (graph.current) void graph.current.close().catch(() => {});
    graph.current = null;
  }
  useEffect(() => {
    active.current = true;
    const devices = navigator.mediaDevices;
    async function refreshDevices() {
      try {
        const available = ((await devices?.enumerateDevices()) || []).filter(
          (device) => device.kind === "audioinput",
        );
        if (!active.current) return;
        setInputs(available);
        setDeviceId((current) =>
          available.some((device) => device.deviceId === current)
            ? current
            : preferredMicrophone(available),
        );
      } catch {}
    }
    void refreshDevices();
    devices?.addEventListener("devicechange", refreshDevices);
    return () => {
      active.current = false;
      attempt.current++;
      devices?.removeEventListener("devicechange", refreshDevices);
      if (media.current) {
        media.current.onstop = null;
        media.current.ondataavailable = null;
        media.current.onerror = null;
        if (media.current.state === "recording") media.current.stop();
      }
      cleanup();
    };
  }, []);

  async function start() {
    if (starting || recording) return;
    const current = ++attempt.current;
    setStarting(true);
    setCaptureMessage("");
    onError("");
    let localStream: MediaStream | null = null;
    try {
      if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder)
        throw new Error(
          "Recording needs microphone access on localhost or HTTPS. Upload audio if your browser does not support recording.",
        );
      const available = await navigator.mediaDevices.enumerateDevices();
      let chosen = deviceId || preferredMicrophone(available);
      const constraints = (id: string): MediaStreamConstraints => ({
        audio: {
          ...(id ? { deviceId: { exact: id } } : {}),
          channelCount: 1,
          echoCancellation: false,
          noiseSuppression: false,
          autoGainControl: true,
        },
      });
      localStream = await navigator.mediaDevices.getUserMedia(
        constraints(chosen),
      );
      if (!active.current || current !== attempt.current) {
        localStream.getTracks().forEach((track) => track.stop());
        return;
      }
      const labeled = await navigator.mediaDevices.enumerateDevices();
      if (!chosen) {
        const physical = preferredMicrophone(labeled);
        if (
          physical &&
          physical !== localStream.getAudioTracks()[0]?.getSettings().deviceId
        ) {
          localStream.getTracks().forEach((track) => track.stop());
          localStream = await navigator.mediaDevices.getUserMedia(
            constraints(physical),
          );
          chosen = physical;
        }
      }
      if (!active.current || current !== attempt.current) {
        localStream.getTracks().forEach((track) => track.stop());
        return;
      }
      stream.current = localStream;
      setInputs(labeled.filter((device) => device.kind === "audioinput"));
      setDeviceId(
        chosen || localStream.getAudioTracks()[0]?.getSettings().deviceId || "",
      );
      const mime = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4"].find(
        (type) => MediaRecorder.isTypeSupported(type),
      );
      const rec = new MediaRecorder(
        localStream,
        mime ? { mimeType: mime } : undefined,
      );
      media.current = rec;
      const chunks: Blob[] = [];
      let maximumLevel = 0,
        measured = false,
        failed = false;
      const started = performance.now();
      rec.ondataavailable = (event) => {
        if (event.data.size) chunks.push(event.data);
      };
      rec.onstop = () => {
        const duration = performance.now() - started,
          blob = new Blob(chunks, { type: rec.mimeType });
        cleanup();
        if (!active.current || current !== attempt.current) return;
        setRecording(false);
        setLevel(0);
        if (failed) return;
        const issue = recordingIssue(
          blob.size,
          duration,
          measured,
          maximumLevel,
        );
        if (issue) {
          setCaptureMessage(issue);
          onError(issue);
          return;
        }
        setCaptureMessage(
          `Recorded ${(duration / 1000).toFixed(1)} seconds. You can listen to the preview below.`,
        );
        handler.current(blob);
      };
      rec.onerror = () => {
        failed = true;
        cleanup();
        if (active.current) {
          setRecording(false);
          onError(
            "The microphone recording failed. Choose another input or upload audio.",
          );
        }
      };
      const track = localStream.getAudioTracks()[0];
      if (track)
        track.onended = () => {
          if (rec.state === "recording") {
            failed = true;
            rec.stop();
            onError(
              "Microphone access stopped. Check your microphone permission and try again.",
            );
          }
        };
      try {
        const context = new AudioContext();
        graph.current = context;
        void context.resume().catch(() => {});
        const source = context.createMediaStreamSource(localStream),
          analyser = context.createAnalyser();
        analyser.fftSize = 1024;
        source.connect(analyser);
        const samples = new Float32Array(analyser.fftSize);
        meter.current = setInterval(() => {
          if (!active.current || context.state !== "running") return;
          analyser.getFloatTimeDomainData(samples);
          const rms = sampleLevel(samples);
          measured = true;
          maximumLevel = Math.max(maximumLevel, rms);
          setLevel(Math.min(1, rms * 8));
          if (maximumLevel >= 0.00001) setHasSignal(true);
        }, 100);
      } catch {
        /* Recording can still work when the input meter is unavailable. */
      }
      onStart?.();
      rec.start(250);
      setRecording(true);
      setSeconds(0);
      setHasSignal(false);
      clock.current = setInterval(
        () => setSeconds(Math.floor((performance.now() - started) / 1000)),
        500,
      );
      autoStop.current = setTimeout(() => {
        if (rec.state === "recording") rec.stop();
      }, 29500);
    } catch (error) {
      localStream?.getTracks().forEach((track) => track.stop());
      cleanup();
      if (active.current && current === attempt.current) {
        const name = error instanceof DOMException ? error.name : "";
        onError(
          name === "NotAllowedError"
            ? "Microphone permission was denied. Allow microphone access for this app in your browser and Windows privacy settings."
            : name === "NotFoundError" || name === "OverconstrainedError"
              ? "The selected microphone is unavailable. Select another input and try again."
              : error instanceof Error
                ? error.message
                : "Microphone access failed.",
        );
      }
    } finally {
      if (active.current && current === attempt.current) setStarting(false);
    }
  }
  return (
    <div className="microphone-control">
      <label>
        Microphone
        <select
          value={deviceId}
          disabled={disabled || recording || starting}
          onChange={(event) => setDeviceId(event.target.value)}
        >
          <option value="">Automatic microphone</option>
          {inputs
            .filter(
              (device) =>
                !["default", "communications"].includes(device.deviceId),
            )
            .map((device, index) => (
              <option key={device.deviceId || index} value={device.deviceId}>
                {device.label || `Microphone ${index + 1}`}
              </option>
            ))}
        </select>
      </label>
      <div className="recorder">
        <button
          type="button"
          className={recording ? "danger" : "primary"}
          disabled={starting || (disabled && !recording)}
          onClick={() => (recording ? media.current?.stop() : void start())}
        >
          {recording ? (
            <Square size={17} aria-hidden="true" />
          ) : (
            <Mic size={17} aria-hidden="true" />
          )}
          {starting
            ? "Opening microphone…"
            : recording
              ? `Stop recording · ${seconds}s`
              : "Record microphone"}
        </button>
        <label className="upload-button">
          <Upload size={17} aria-hidden="true" />
          Upload audio
          <input
            type="file"
            accept="audio/*"
            disabled={disabled || recording || starting}
            onChange={(event) => {
              const file = event.target.files?.[0];
              if (file) {
                if (file.size > 20 * 1024 * 1024)
                  onError("Audio must be smaller than 20 MB.");
                else if (!file.size) onError("The audio file is empty.");
                else onAudio(file);
              }
              event.target.value = "";
            }}
          />
        </label>
        <span className="muted">30 seconds maximum</span>
      </div>
      {recording && (
        <div className="input-level" role="status">
          <label>
            Microphone input
            <meter
              min={0}
              max={1}
              value={level}
              aria-label="Microphone input level"
            />
          </label>
          <span
            className={seconds >= 3 && !hasSignal ? "destructive" : "muted"}
          >
            {hasSignal
              ? "Sound detected. Keep speaking naturally."
              : seconds >= 3
                ? "No sound yet. Check your microphone or stop and select another input."
                : "Speak now — the meter should move."}
          </span>
        </div>
      )}
      {captureMessage && (
        <p className="muted" role="status">
          {captureMessage}
        </p>
      )}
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
