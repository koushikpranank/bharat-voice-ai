"""Measure two short local speech clips. No uploads, emotion scores or identity claims."""
import argparse
import hashlib
import json
import math
from pathlib import Path

import numpy as np

from services.audio import decode


def analyze(path):
    # Optional packages stay outside the application runtime dependency set.
    import parselmouth
    import pyloudnorm as pyln
    from faster_whisper.vad import VadOptions, get_speech_timestamps
    from scipy.signal import resample_poly, welch

    raw = Path(path).read_bytes()
    audio, source_rate = decode(raw)
    original = audio.mean(axis=1).astype(np.float64)
    if np.max(np.abs(original)) < .00001:
        raise ValueError("No measurable audio signal")
    divisor = math.gcd(source_rate, 16000)
    samples = resample_poly(original, 16000 // divisor, source_rate // divisor)
    sound = parselmouth.Sound(samples, sampling_frequency=16000)
    pitch = sound.to_pitch_ac(time_step=.01, pitch_floor=60, pitch_ceiling=500, very_accurate=True)
    f0 = pitch.selected_array["frequency"]
    cc = sound.to_pitch_cc(time_step=.01, pitch_floor=60, pitch_ceiling=500, very_accurate=True)
    other = np.interp(pitch.xs(), cc.xs(), cc.selected_array["frequency"])
    both = (f0 > 0) & (other > 0)
    agreement = float(np.mean(abs(12*np.log2(f0[both]/other[both])) < 2)) if both.any() else None
    contours = np.array([np.sqrt(np.mean(samples[i:i+320]**2)) for i in range(0, len(samples)-319, 160)])
    db = 20*np.log10(np.maximum(contours, 1e-8))
    speech = get_speech_timestamps(samples.astype(np.float32), VadOptions(
        threshold=.5, min_speech_duration_ms=150, min_silence_duration_ms=150, speech_pad_ms=30))
    regions = [{"start": round(x["start"]/16000, 3), "end": round(x["end"]/16000, 3)} for x in speech]
    gaps = [{"start": a["end"], "end": b["start"], "seconds": round(b["start"]-a["end"], 3)}
            for a, b in zip(regions, regions[1:]) if b["start"]-a["end"] >= .15]
    duration = len(samples)/16000
    speech_time = sum(x["end"]-x["start"] for x in regions)
    frequencies, power = welch(samples, fs=16000, nperseg=1024)
    bands = {f"{lower}-{upper} Hz": round(100*power[(frequencies >= lower)&(frequencies < upper)].sum()/power.sum(), 2)
             for lower, upper in [(60, 200), (200, 500), (500, 2000), (2000, 5000), (5000, 8000)]}
    voiced = f0[f0 > 0]
    low, median, high = np.percentile(voiced, [10, 50, 90]) if voiced.size else [None]*3
    active = np.zeros(len(db), dtype=bool)
    times = np.arange(len(db))*.01+.01
    for region in regions:
        active |= (times >= region["start"]) & (times <= region["end"])
    values = db[active & (db > np.max(db)-30)]
    level_span = float(np.percentile(values, 90)-np.percentile(values, 10)) if values.size else None
    quiet_threshold = max(-80, 20*np.log10(abs(samples).max())-36)
    quiet = db < quiet_threshold
    changes = np.diff(np.r_[False, quiet, False].astype(int))
    energy_gaps = [{"start": round(a*.01, 3), "end": round(min(duration, b*.01+.01), 3)}
                   for a, b in zip(np.flatnonzero(changes == 1), np.flatnonzero(changes == -1))
                   if (b-a)*.01 >= .10 and a > 0 and b < len(db)]
    from services.standard_voice.delivery import edge_silence
    return {
        "source_file": str(Path(path).resolve()), "sha256": hashlib.sha256(raw).hexdigest(),
        "duration_s": round(duration, 3), "source_rate_hz": source_rate,
        "pitch_median_hz": round(float(median), 1) if median is not None else None,
        "pitch_p10_hz": round(float(low), 1) if low is not None else None,
        "pitch_p90_hz": round(float(high), 1) if high is not None else None,
        "pitch_p10_p90_span_semitones": round(float(12*np.log2(high/low)), 2) if low is not None else None,
        "pitch_method_agreement": round(agreement, 3) if agreement is not None else None,
        "integrated_loudness_lufs": round(float(pyln.Meter(source_rate).integrated_loudness(original)), 2),
        "rms_dbfs": round(float(20*np.log10(np.sqrt(np.mean(original**2)))), 2),
        "sample_peak_dbfs": round(float(20*np.log10(abs(original).max())), 2),
        "near_full_scale_samples_pct": round(float(100*np.mean(abs(original) >= .999)), 4),
        "speech_s": round(speech_time, 3), "vad_non_speech_pct": round(100*(duration-speech_time)/duration, 1),
        "vad_internal_gaps": gaps, "leading_non_speech_s": regions[0]["start"] if regions else duration,
        "trailing_non_speech_s": round(max(0, duration-regions[-1]["end"]), 3) if regions else duration,
        "quiet_edge_leading_s": round(edge_silence(samples, 16000)/16000, 3),
        "quiet_edge_trailing_s": round(edge_silence(samples, 16000, True)/16000, 3),
        "energy_quiet_threshold_dbfs": round(float(quiet_threshold), 2),
        "energy_quiet_gaps_ge_100ms": energy_gaps,
        "active_level_p10_p90_span_db": round(level_span, 2) if level_span is not None else None,
        "spectral_energy_pct": bands, "speech_regions": regions,
        "tracks": {"pitch_times_s": np.round(pitch.xs(), 3).tolist(),
                   "pitch_hz": [round(float(x), 2) if x else None for x in f0],
                   "rms_times_s": np.round(times, 3).tolist(), "rms_dbfs": np.round(db, 2).tolist(),
                   "spectrum_freq_hz": np.round(frequencies, 1).tolist(),
                   "spectrum_relative_db": np.round(10*np.log10(np.maximum(power/power.max(), 1e-12)), 2).tolist()},
    }


def plot_comparison(results, destination):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    colors = ["#155e75", "#b45309", "#334155", "#7c3aed"]
    figure, axes = plt.subplots(3, 1, figsize=(12, 10), constrained_layout=True)
    for (label, value), color in zip(results.items(), colors):
        track = value["tracks"]
        f0 = np.array([x if x else np.nan for x in track["pitch_hz"]])
        axes[0].plot(track["pitch_times_s"], f0, label=label, color=color, linewidth=1.3)
        axes[1].plot(track["rms_times_s"], track["rms_dbfs"], label=label, color=color, linewidth=1, alpha=.8)
        axes[2].plot(track["spectrum_freq_hz"], track["spectrum_relative_db"], label=label, color=color, linewidth=1.2)
    axes[0].set(title="Voiced fundamental frequency (unvoiced frames are gaps)", xlabel="Time from each clip's start (seconds)", ylabel="F0 (Hz)", ylim=(60, 350))
    axes[1].set(title="Digital level envelope: 20 ms RMS windows, 10 ms steps", xlabel="Time from each clip's start (seconds)", ylabel="Level (dBFS)", ylim=(-65, 0))
    axes[2].set(title="Spectral shape: each clip normalized to its own spectral maximum", xlabel="Frequency (Hz)", ylabel="Relative power (dB)", xlim=(60, 8000), ylim=(-65, 3), xscale="log")
    for axis in axes:
        axis.legend(loc="upper right", fontsize=9)
        axis.grid(alpha=.18)
        axis.spines[["top", "right"]].set_visible(False)
    figure.suptitle("Local speech comparison — acoustic measurements, not an identity or emotion score", fontsize=14)
    figure.savefig(str(destination)+".png", dpi=160)
    figure.savefig(str(destination)+".svg")
    plt.close(figure)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("sample", type=Path)
    parser.add_argument("--output", type=Path, default=Path(".local/audio-comparison"))
    parser.add_argument("--reference-text", type=Path, help="Optional speaker-confirmed text for whitespace-word rate")
    parser.add_argument("--sample-text", type=Path, help="Optional actual TTS input text")
    args = parser.parse_args()
    results = {"Reference recording": analyze(args.reference), "Generated sample": analyze(args.sample)}
    for label, text_path in [("Reference recording", args.reference_text), ("Generated sample", args.sample_text)]:
        if text_path:
            words = len(text_path.read_text(encoding="utf-8").split())
            results[label]["written_words"] = words
            results[label]["written_words_per_minute"] = round(60*words/results[label]["duration_s"], 1)
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "metrics.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    plot_comparison(results, args.output / "comparison")
    print(f"Saved local measurements and scientific plots to {args.output}. No audio was uploaded.")


if __name__ == "__main__":
    main()
