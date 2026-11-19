# Acoustic comparison and calm delivery

The user asked for a careful comparison of a supplied recording with generated speech, including pitch, silence, pace, pauses, fillers, modulation and emotional appropriateness. Analysis ran locally. Individual recordings, confirmed words, acoustic measurements, charts and listening candidates remain under ignored `.local/audio-comparison`; they are not pushed to GitHub.

## Decisions

- Compare the original files, then generate matched-word takes using the speaker-confirmed text. A short sample with a different sentence cannot establish matched speaking pace or vowel-level timbre. Automatic language detection was uncertain, so its guessed transcript was excluded from rate/filler conclusions.
- Use a naturally lower-register Venkatesh checkpoint when the prior stock voice's register differs substantially. Keep the existing stock voice available through setup. Do not attempt an identity match by shifting the entire waveform or copying microphone coloration.
- Default standard speech to Calm delivery, with Natural available in the collapsed Delivery options. No lexical rewrite, translation, inserted filler, fake breath or automatic emotion classification is introduced.
- Calibrate duration separately for the two stock checkpoints. The lower voice's unmodified pace was faster; applying the original voice's duration scale to it was insufficient. Calm uses length scale 1.55 for Venkatesh and 1.10 for Padmavathi, not a promised universal percentage change in words per minute.
- Calm uses generator noise 0.55, width noise 0.65 and volume 0.55. These are synthesis parameters, not an emotional-intelligence model. Native pitch variation remains; a close median F0 does not establish matching intonation, timbre or identity.
- Ensure at least 120 ms of quiet at the start, 180 ms at the end and 320 ms between phonemizer sentence chunks. Existing quiet space counts toward the target. Six-ms fades soften boundaries. Unpunctuated text does not receive guessed semantic sentence breaks.
- Measure digital loudness rather than claim calibrated physical sound level. Keep modest headroom instead of normalizing every sentence to full scale. Match overall pace using confirmed words; keep pronunciation/naturalness acceptance as a listening task.

## Reproduce a private comparison

The optional analysis tools do not become API runtime dependencies. With the project's base and STT dependencies already installed:

```powershell
.\.tools\uv-bootstrap\bin\uv.exe pip install --python .venv/Scripts/python.exe -r scripts/requirements-acoustic-analysis.txt
.\.venv\Scripts\python.exe scripts/compare_voice_audio.py C:/path/to/reference.weba C:/path/to/generated.wav --reference-text C:/path/to/confirmed-reference.txt --sample-text C:/path/to/tts-input.txt --output .local/private-comparison
```

Quote paths that contain spaces. Clips must be 0.5–30 seconds, matching the current audio decoder's input limit. The script saves local JSON measurements and PNG/SVG scientific plots. Keep private outputs in `.local/` or `evaluations/private/`; do not add them to Git.

Pitch uses Praat raw autocorrelation and a cross-correlation consistency check at 10-ms steps, 60–500 Hz. The audio is analyzed at 16 kHz using polyphase resampling; original levels are retained for integrated LUFS and sample-peak measurement. Level envelopes use 20-ms RMS windows with 10-ms steps. Welch spectra are normalized for shape comparison, not absolute loudness. The script reports both Silero VAD intervals and energy-defined quiet intervals because they can disagree on short gaps. Quiet consonants, breaths, noise, recording gain, different phonemes and take-to-take synthesis variation limit interpretation. File sampling rate is not vocal pitch.

Filler counts require a trustworthy transcript and listening/alignment. Politeness particles and acknowledgments are not automatically treated as hesitation. No emotion, personality, clinical voice-health or speaker-identity score is derived from these measurements. Context-sensitive empathy additionally needs suitable response wording and native-speaker listening feedback; slower speech alone does not prove emotional intelligence.

## Validation

Tests cover both voice-specific duration settings, unchanged text passed to Piper, default/explicit delivery selection, invalid profile rejection, waveform preservation outside fades, quiet-boundary padding without duplication, smooth edges, non-finite input rejection and the existing API access checks. Local matched-word candidates were measured and a real studio request returned the configured lower-register checkpoint with `X-Delivery-Profile: calm`. Listen to actual output before making pronunciation or naturalness claims.

Methods and controls: [Parselmouth](https://parselmouth.readthedocs.io/en/stable/api_reference.html), [Praat raw autocorrelation](https://www.fon.hum.uva.nl/praat/manual/pitch_analysis_by_raw_autocorrelation.html), [Piper Python synthesis API](https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/API_PYTHON.md).
