# Bhavana: female bilingual voice alongside Srinivas

Bhavana uses the same pinned Hima ONNX INT8 model as Srinivas, with a native female speaker preset. Both voices use the same Telugu/English normalization, pronunciation rules, seed, original pacing configuration, and subtle emotion profiles. Srinivas remains available and its frozen profile is unchanged.

Select **Bhavana** under **Speaking voice** in the Playground or Voice assistant. English stays in English letters and Telugu stays in Telugu script. Existing tuning sliders remain available. The female timbre is a separate native speaker; subjective similarity, accent and paragraph naturalness require listening review.

The optimized CPU service shares one model and one inference lane between both speakers. The preset vectors were already present in the downloaded model assets, so this adds no model download or second inference process. Approved audio caches include speaker identity, text and delivery in their keys. Changing the selected voice clears the previous expression transition state; a female request cannot reuse cached male speech.

Both `/v1/tts/realtime/stream` and `/v1/assistant/stream` accept `"voice": "bhavana"` or `"srinivas"`. Omitting the field retains Srinivas. `/v1/tts/standard` also accepts Bhavana and retains Playground pacing/pronunciation/tone controls. The assistant forwards the chosen voice through every LLM clause. An unavailable or unsupported profile is rejected instead of silently substituting a speaker.

`configs/bilingual-voice-bhavana-lock.json` freezes the female speaker with the same model asset checksums and shared settings as `configs/bilingual-voice-lock.json`. Startup validates both. The dedicated Dockerfile includes both profiles and the same single model asset bundle.

Five female reference WAVs are stored locally under `.local/voice-reference-bhavana/`. The optimized runtime preserved each reference's sample length, with at most one PCM16 sample-level difference. The same regression check passed for the five existing Srinivas references.

The shared mixed payment sentence lasts **2.88 seconds with Srinivas** and **2.96 seconds with Bhavana**, using the same pace setting. Speaker-specific rhythm naturally varies with text: the female happy/empathetic samples were longer. No artificial pitch shift or global forced timing match is applied.

To repeat reference checks:

```sh
.venv/bin/python -m scripts.compare_frozen_voice --lock configs/bilingual-voice-bhavana-lock.json --references .local/voice-reference-bhavana --output .local/bhavana-validation/voice-comparison.json
.venv/bin/python -m scripts.compare_frozen_voice
```

Generated audio and local reference recordings remain ignored by Git. Automated routing/cache tests verify speaker selection and separation; they do not establish human naturalness or pronunciation approval.

## Bright, warm and playful studio preset

In the Playground, choose **Delivery category → Bright, warm & playful · Bhavana**. This selects Bhavana, manual Happy delivery, native 1.0 pace, original tone, +1 dB gain, −1 dB bass and +2 dB clarity. All tuning bars stay editable. There is no pitch shift, inserted filler or forced WPM target. It uses the existing subtle happy DSP profile; this is a studio tonal treatment, not a newly trained expressive model. Srinivas and the frozen original settings are unchanged.

The supplied campaign script is saved in `examples/bright-female-campaign.te.txt`. To render it with complete paragraph pauses, using the already-running local CPU service:

```sh
.venv/bin/python -m scripts.render_bright_female
```

The renderer requests the same speaker and delivery for every paragraph, adds 400 ms paragraph boundaries without overlapping words, and applies the light EQ once. It saves the complete WAV, opening preview, un-EQ'd happy comparison and measurements under `.local/bhavana-bright/`. It fails on any unsuccessful paragraph instead of presenting an incomplete file as complete. It reads the existing local admin credential without printing it.

The 25 November 2026 local render completed all eleven paragraphs: **56.81 seconds** of audio, **16.69 seconds** wall time, peak **0.758**, and **zero clipped samples**. These are offline rendering measurements, not conversational latency or human listening approval. The script's product/pricing claims are user-provided narration, not verified platform capabilities.

## Promotional videos: bright and full

Choose **Delivery category → Promotional videos · bright & full**. It selects Bhavana and the same gentle Happy profile, with a 115 WPM target, +2 dB volume, +3 dB clarity, +2 dB vocal fullness, +2 dB air, neutral bass and 45% compression. Fillers stay off. Fullness lifts the 180–700 Hz vocal region; air lifts roughly 4.5–9 kHz at the native sample rate. The dynamics control uses RMS compression with a 10 ms attack, 160 ms release and a soft knee. The existing output soft limiter retains headroom. The three new bars are independently adjustable and default to zero in the other categories.

The preset uses pitch-preserving tempo adjustment for a more concise read. It does not train expressive prosody, guarantee pronunciation, or establish that an audience will pay attention. Native listening and a campaign audience test remain the appropriate checks for those goals. No extra model, GPU or inference worker is added; the extra processing runs in the existing Playground audio path, outside the frozen conversational TTS engine.

To master the complete existing native-happy campaign recording, without re-synthesizing or stacking effects on the previous bright export:

```sh
.venv/bin/python -m scripts.render_promotional_voice
```

The renderer checks the source manifest against the script, then saves WAV, MP3 and measurements under `.local/bhavana-promotional/`. It requires the native source produced by `scripts.render_bright_female`; for new text generate a corresponding native source first. The 26 November 2026 export is **49.58 seconds**, with peak **0.875**, no clipped samples and active RMS **−15.99 dBFS** (not an integrated LUFS measurement). Local postprocessing, including MP3 encoding, took **0.37 seconds**. Playback must still be reviewed for Telugu clarity and tone.
