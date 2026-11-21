# Context-aware emotional speech: proposed build plan

Status: **plan for review; not implemented**. Baseline: Phase 16 (`b1f802c`), with Venkatesh male and Padmavathi female Telugu voices. This document does not change the running voices or claim new training results.

## Intended experience

A user chooses either voice, enters text and selects Auto emotion. The system considers the wording and available conversation context, identifies where the intended delivery changes, then generates speech with those changes. A preview highlights the relevant passages and lets the user correct an emotion or reduce its strength. The original words remain unchanged.

First release: neutral, happy, sad and angry, plus an uncertain classification that falls back to neutral/calm delivery. Existing calm, warm and empathetic options remain compatible. Add other emotions only after testing these four reliably in Telugu.

Proposed delivery directions, to tune independently for each voice:

- **Happy:** fuller/warmer sound, livelier energy and intonation, slightly brisker phrasing and short, clean pauses.
- **Sad:** softer, slightly lower and more restrained delivery, a little slower, with more space between phrases. Keep consonants and quiet words audible.
- **Angry:** firmer energy, clearer stress and a modest pitch rise where appropriate. Keep the selected voice recognizable; raising playback speed or simply shouting is not the implementation.
- **Neutral:** the current selected voice's normal pace, warmth and concise pauses.

These are starting directions, not universal acoustic laws. Pitch alone cannot produce believable emotion. Speaker, language, intensity, rhythm, vocal quality and context all matter. The male and female presets must be judged separately.

## What exists and what is missing

`services/sentiment.py` currently classifies an entire text as positive, negative, neutral or uncertain and chooses one warm/empathetic/calm preset. It does not classify happy versus sad versus angry, inspect conversation history, or locate emotional changes within a passage. `services/standard_voice/delivery.py` adjusts timing, level and tonal balance. Neither installed Piper checkpoint exposes a learned happy/sad/angry control through our adapter.

[Piper's synthesis configuration](https://github.com/OHF-Voice/piper1-gpl/blob/main/src/piper/config.py) exposes duration, noise and volume controls; it does not supply an emotion label or a direct pitch parameter. A first local implementation can provide useful **emotion-guided delivery**, but convincing learned emotional speech needs a separately evaluated expressive engine or fine-tuning. The experimental cloning model's existing word errors also remain a separate problem.

## Processing design

```mermaid
flowchart LR
  A[Exact text + bounded context] --> B[Deterministic sentence/clause spans]
  B --> C[Contextual emotion labels + uncertainty]
  C --> D[Manual overrides + delivery policy]
  D --> E[Selected voice + supported prosody controls]
  E --> F[Complete speech segments + natural joins]
  F --> G[Audio + applied segment timeline]
```

1. Retain the original text and assign stable IDs to sentence/clause spans. The language model labels those IDs; it does not rewrite the text or invent offsets. Validate complete, ordered coverage, with boundaries that do not split Telugu combining characters. Use Unicode code-point offsets internally and convert explicitly for the browser's UTF-16 indexing.
2. Analyze all spans together with the chosen language, task and a bounded recent conversation window. Start with the existing pinned local Ollama model and its 4,096-token budget; evaluate it before adding a larger model. An initial limit is six recent turns, truncated to fit the budget. Standalone Playground text works without a history.
3. Return an emotion, low/medium/high intensity, a short explanation and clear/ambiguous/unknown status for each span. Intensity expresses delivery strength, not confidence. Do not display a model-generated percentage as calibrated certainty.
4. Distinguish the emotion described in text from the tone appropriate for speaking it. Reading an angry quotation can use an angry delivery. Replying to an angry customer's complaint generally calls for calm, practical empathy. Negation, quoted speakers, sarcasm and changes over time must be considered.
5. Apply manual overrides before automatic suggestions. Use the selected voice's pace/tone as the base and make bounded relative adjustments. Respect an explicit Original tone choice. Record which controls actually ran; do not claim pitch or learned expression if the engine did not apply them.
6. Generate complete clauses/sentences rather than isolated words. Keep one speaker and engine across a render, merge adjacent compatible spans, and join only at suitable quiet boundaries. Do not crossfade away final consonants or insert a long pause at every label.
7. Return timestamps derived from the generated audio lengths and actual joins. These are segment timings; word-level alignment is a separate capability and must not be fabricated.

Example intended interpretation:

- `ఈ విజయం నాకు చాలా సంతోషంగా ఉంది!` → happy, fuller delivery.
- `కానీ అతను రాలేకపోవడం బాధగా ఉంది.` → sad, softer delivery.
- `మళ్లీ అబద్ధం చెప్పావని నాకు కోపంగా ఉంది!` → angry, firmer delivery.

These are design examples, not measured classifications from a newly built system.

## Phase 17 — Context understanding and editable emotion preview

**Build:** an emotion-plan schema and analyzer, deterministic span validation, bounded context handling, manual span overrides and a compact preview. Proposed service: `services/emotion.py`; proposed endpoint: `POST /v1/emotion/plan`. Keep `sentiment.py` as a backward-compatible interface instead of quietly changing existing callers.

**Why first:** selecting an inappropriate emotion cannot be repaired by a better waveform model. Separate understanding errors from speech-rendering errors before tuning voices.

**Demonstration:** a mixed Telugu passage shows different labels in the right places; the user can change one label without rewriting the passage. Ambiguous, malformed or unavailable analysis uses neutral/calm delivery and explains that fallback.

**Verify:** original text/coverage invariants, tenant/context isolation, instruction-like text treated as content, and a native-labeled Telugu set covering negation, quotations, sarcasm, mixed emotion and Telugu-English code switching. Create 120 initial cases, split by scenario/template into development and held-out material. A provisional target is macro-F1 at least 0.80 on clearly labeled held-out spans, with ambiguity behavior reported separately. It is a target, not a current score or a guarantee on all Telugu text.

**Exit:** review real predicted spans and failure cases before enabling automatic emotional audio.

## Phase 18 — Audible delivery for both existing voices

**Build:** per-voice happy/sad/angry/neutral presets, intensity blending, bounded pace/energy/tonal adjustments and an independent pitch-processing experiment. Keep Venkatesh and Padmavathi selectable. First compare low and medium intensity; strong expression comes after clarity checks.

For the offline pitch experiment, start with small shifts around each voice's baseline, generally within about 1–1.5 semitones. Evaluate a duration-preserving, formant-preserving method and its dependency/runtime requirements before choosing it. If it sounds artificial, changes speaker likeness or harms wording, omit pitch from the local release and report that limitation. A uniform pitch shift is not a substitute for a learned intonation contour.

**Why:** reuse the working local checkpoints for a practical first result while testing whether signal processing is sufficient. The implementation must not call basic equalization an expressive neural model.

**API/storage work:** introduce a proposed `POST /v1/tts/expressive` response containing audio playback information and the applied segment plan. Use short-lived, tenant-scoped stock-speech renders for its audio. Existing generated-media authorization is tied to recorded voice profiles, so it must not be reused blindly for stock voices. Preserve the existing direct-WAV `/v1/tts/standard` route for compatibility.

**Verify:** clearly distinguish the styles on both voices, preserve words and speaker character, keep output finite and unclipped, and report actual pace, gain, pitch support and pauses. Keep the male neutral greeting near its existing two-second behavior. Emotional passages may naturally take longer; never truncate words to force all emotions into two seconds.

**Exit:** local neutral/emotion A/B clips and per-control metadata; label this release emotion-guided delivery unless native evaluation supports a stronger claim.

## Phase 19 — Natural transitions, app integration and acceptance testing

**Build:** full Auto/Manual/Off behavior, one intensity control, expandable per-span editing and a synchronized playback highlight. A normal Generate action performs the analysis and render; preview is optional. Changing text, voice or context invalidates an older plan. Bind overrides to the current text hash and validate them server-side.

Add plan/preset/model versions to render metadata, bounded caching keyed by text plus context revision/language/voice/settings, deadlines, cancellation and neutral fallback. Reuse tenant access, encryption, retention and request-size limits. Keep model details in expandable diagnostics rather than the normal speaking flow.

**Why:** correct emotion labels still sound unnatural if transitions jump, pauses stack or old previews use a different voice. This phase tests the complete experience rather than treating individual DSP controls as acceptance.

**Proposed pilot:** ten held-out sentences × four delivery styles × two voices = 80 clips, rated in randomized order by at least three native Telugu listeners. Test mixed passages separately and report results by voice/emotion, with uncertainty.

Provisional acceptance targets:

- At least 75% recognition of the intended style in a blinded four-way pilot, with results for each voice and emotion rather than only a pooled average.
- Naturalness and same-voice consistency averaging at least 4/5, with no material decline against matched neutral baselines. Expand the study before making general quality claims.
- Native pronunciation review finds no critical name/number changes; independent ASR is a secondary regression check and does not overrule listeners.
- No clipped samples, chopped syllables, accidental inserted words or audible joining clicks. Verify actual pause timings and stable listening level.
- Measure warm/cold latency, first-audible p50/p95, peak memory and failure/fallback rates on the real laptop. Set a performance budget from those measurements rather than promising a new fixed latency now.

**Exit:** publish the successful and failed cases. If expression or naturalness is insufficient, proceed to Phase 20 rather than increasing pitch/volume until the voice sounds distorted.

## Phase 20 — Learned emotional speech and data/model adaptation

**Build:** benchmark an emotion-conditioned acoustic/speech model and fine-tune only if a suitable baseline fails. This phase supplies the learned stress, pitch contours, vocal quality and phrasing that the stock-control approach cannot reliably create.

Current candidates and decision constraints, checked on 20 November 2026:

- [Indic Parler-TTS](https://huggingface.co/ai4bharat/indic-parler-tts) accepts descriptive style/pitch/rate prompts, but its card's ten officially emotion-supported languages do not include Telugu. Telugu emotion requires a benchmark. It also has an access gate and different stock speakers; it cannot be assumed to preserve Venkatesh/Padmavathi.
- [Indic-Speak](https://huggingface.co/bodhan-ai/indic-speak) exposes style labels, but its publisher marks style control preview-quality and says it has no voice cloning. Its card describes a 3.78B-parameter speech LM, an access gate and custom terms. It is a comparison candidate, not an already selected solution or a guaranteed fit for the 4 GB GPU.
- [Rasa](https://huggingface.co/datasets/ai4bharat/Rasa) is the first expressive-data candidate: its current card lists 44 speaker-language pairs across 22 languages, including male/female Telugu, and CC BY 4.0 with gated access. Inspect actual Telugu emotion labels, counts, speakers and train/test exclusions before selecting a subset. Do not assume every language contains equal coverage of every emotion. The older paper's three-language release is not the full current card.

Keep data under a proposed ignored `data/emotion/` store with source revisions, attribution, original transcripts, emotion/intensity annotations, speaker metadata and quality flags. Separate text-only emotion examples from expressive speech training. Collect missing authorized Telugu performances if the required emotions or voices are not represented. Split by speaker/text/source-family as appropriate to the evaluation task, and keep genuine unseen-speaker evaluation separate from same-speaker voice adaptation.

The current laptop has 4 GB VRAM. Profile inference and a small adaptation batch before choosing full precision, quantization, adapters or offloading. Larger training needs a concrete hardware and cost estimate first; no paid GPU or gated access is authorized by writing this plan. Training from scratch is not the efficient first step for this feature, especially given the existing scratch model's failed word-accuracy check.

If exact continuity with the two current voices is mandatory, verify usable matching-speaker expressive data and adaptation quality. Otherwise introduce an expressive model's voices as clearly named additional options, rather than silently relabeling different speakers as Venkatesh or Padmavathi. Emotion-capable personal cloning additionally requires fixing its current pronunciation and identity gaps.

**Exit:** native emotional/naturalness/identity acceptance on Telugu. Extend to Hindi, Kannada, Malayalam and Tamil one language at a time after native evaluation; configuration support is not proof of equivalent emotion quality.

## Delivery order and GitHub organization

Recommended order: **17 → 18 → 19 → 20 if learned expression is needed to meet the goal**. Phases 17–19 are the practical local delivery track; Phase 20 is the expressive-model track. Neither track alone should be advertised as proven human emotional intelligence without its quality evidence.

Each implemented phase gets its own commit/tag, working notes, sample-generation commands and actual test/evaluation results. Weights, recordings, transcripts, generated clips and credentials remain ignored; version only code, schemas, source references and aggregate evidence. Do not create implementation-complete tags for the proposed phases now.

This planning change contains documentation only. No emotion analyzer upgrade, new voice processing, model installation, dataset download or training was performed for it.
