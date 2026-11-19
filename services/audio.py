import io
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf
from fastapi import HTTPException


def wav_bytes(audio, sample_rate):
    output = io.BytesIO()
    sf.write(output, audio, sample_rate, format="WAV", subtype="PCM_16")
    return output.getvalue()


def decode(raw: bytes):
    """Decode browser WebM/Ogg or WAV in a bounded, isolated temp directory."""
    import imageio_ffmpeg
    try:
        with tempfile.TemporaryDirectory(prefix="bharat-decode-") as temp:
            source = Path(temp) / "upload"
            output = Path(temp) / "decoded.wav"
            source.write_bytes(raw)
            result = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-nostdin", "-hide_banner", "-loglevel",
                                     "error", "-protocol_whitelist", "file,pipe", "-i", str(source), "-t", "31",
                                     "-vn", "-c:a", "pcm_s16le", "-y", str(output)],
                                    capture_output=True, timeout=20)
            if result.returncode:
                raise ValueError("Undecodable audio")
            audio, sample_rate = sf.read(output, dtype="float32", always_2d=True)
        if sample_rate < 8000 or sample_rate > 192000 or not np.isfinite(audio).all():
            raise ValueError("Invalid audio sample rate or samples")
        duration = len(audio) / sample_rate
        if not .5 <= duration <= 30:
            raise ValueError("Audio duration must be between 0.5 and 30 seconds")
        return audio, sample_rate
    except (ValueError, RuntimeError, OSError, subprocess.TimeoutExpired):
        raise HTTPException(422, "Invalid audio: use a valid 0.5–30 second recording") from None


def analyze(audio, sample_rate, backend="basic"):
    mono = audio.mean(axis=1)
    # 20 ms RMS frames are a transparent fallback, not a learned VAD or speaker detector.
    window = max(1, int(sample_rate * .02))
    frames = [mono[i:i + window] for i in range(0, len(mono), window)]
    rms = np.array([np.sqrt(np.mean(frame ** 2)) for frame in frames])
    clipping = float(np.mean(np.abs(audio) >= .995))
    level = float(np.sqrt(np.mean(mono ** 2)))
    threshold = max(.008, float(np.percentile(rms, 20)) * 2)
    flags = rms > threshold
    segments, start = [], None
    for index, active in enumerate([*flags, False]):
        if active and start is None:
            start = index * .02
        elif not active and start is not None:
            end = min(index * .02, len(mono) / sample_rate)
            if end - start >= .06:
                segments.append({"start": round(start, 3), "end": round(end, 3)})
            start = None
    result = {"features_version": "acoustic_v1", "duration_ms": round(len(mono) / sample_rate * 1000),
              "sample_rate": sample_rate, "channels": audio.shape[1], "rms": round(level, 5),
              "clipping_fraction": round(clipping, 6), "rms_contour": rms.round(5).tolist(),
              "frame_ms": 20, "segments": segments, "vad": {"engine": "rms_fallback", "validated": False},
              "alignment": {"status": "unavailable", "reason": "No per-language validated aligner installed"},
              "pitch": {"status": "unavailable"},
              "speaker_identity": {"status": "unavailable", "multiple_speakers_checked": False}}
    if backend == "full":
        try:
            import librosa
            import torch
            from silero_vad import get_speech_timestamps, load_silero_vad
            speech16 = librosa.resample(mono, orig_sr=sample_rate, target_sr=16000)
            vad = load_silero_vad()
            timestamps = get_speech_timestamps(torch.from_numpy(speech16), vad, sampling_rate=16000,
                                               return_seconds=True)
            result["segments"] = timestamps
            result["vad"] = {"engine": "silero", "validated": False}
            f0, voiced, _ = librosa.pyin(speech16, sr=16000, fmin=50, fmax=600)
            finite = f0[np.isfinite(f0)]
            result["pitch"] = {"status": "measured", "engine": "librosa.pyin", "unit": "Hz",
                               "sample_rate": 16000, "voiced_fraction": float(np.mean(voiced)),
                               "percentiles": np.percentile(finite, [10, 50, 90]).tolist() if len(finite) else []}
        except ImportError:
            result["analysis_warning"] = "Full analysis unavailable: install the analysis extra"
    reasons = []
    if clipping > .01:
        reasons.append("clipping")
    if level < .008:
        reasons.append("too_quiet")
    if len(mono) / sample_rate < 3:
        reasons.append("too_short_for_reference")
    if not result["segments"]:
        reasons.append("no_speech_candidate")
    if audio.shape[1] > 2:
        reasons.append("unsupported_channel_count")
    result["rejection_reasons"] = reasons
    result["quality_score"] = round(max(0, 1 - clipping * 10) * min(1, level / .04), 3)
    return result
