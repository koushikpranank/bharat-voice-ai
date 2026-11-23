# Changes after the initial pilot delivery


## 23 November 2026 — CPU studio, contextual delivery, and bilingual previews

Implemented and exercised the local studio on Apple M4 Pro. Added CPU-only Ollama request options and launcher configuration, configurable Whisper CPU threads, opt-in short-turn transcription with an isolated encoder window, concise spoken LLM prompts, and direct Piper assistant playback. Pinned PyAV 16.1.0 after a real transcription request exposed an incompatible decoder argument in PyAV 19.

Added context-aware reading emotions, sentence-by-sentence classification, manual happy/excited/sad/angry styles, small voice dynamics changes, and cosine-smoothed sentence boundaries. Reduced accumulated bass gain and removed upper-frequency damping after inspection of a user-reported muffled clip. Removed the experimental script-by-script speaker switch and the later English-fragment stretching path. Piper again synthesizes full sentences with a single voice and pace.

Added Playground pacing presets, speaking-rate/pause/volume/bass/clarity/filler sliders, voice-default restoration, generated WPM/filler metadata, and same-language pronunciation corrections. Original voice delivery is the default. Fillers and target-rate stretching are optional.

Added the pinned Hima ONNX CPU preview with Bhavana and Srinivas as additional speaking voices, explicit local installation, source-entrypoint checksum verification, four-thread CPU inference, and consistent speaker selection across Telugu and English. Tested a supplied mixed-language paragraph and standalone English. Native-listener quality, full-paragraph pronunciation, automatic emotion correctness, and a subsecond bilingual pipeline remain open acceptance goals.

Added [the CPU voice studio guide](CPU_VOICE_STUDIO.md) covering setup, dependencies, API additions, privacy boundaries, timing context, and observed limitations. Validation details for this publication are recorded in the publication entry in [current status](STATUS.md). Model downloads, credentials, recordings, generated examples, and local environments remain in ignored storage.

## 21 November 2026 — Apple-silicon migration preparation

Added an offline private transfer exporter/restorer, consistent SQLite/encrypted-media snapshot, readable visible-message backup, per-file/archive checksums, Mac path rebasing with key preservation, native dependency setup and a cross-platform local launcher. The reference worker now selects CUDA/MPS/CPU explicitly, preserving float16 CUDA inference and using float32 on MPS/CPU. Shared inference requirements are separated from platform-specific Torch wheels. Corpus audio paths can relocate at load time without rewriting their original manifest/fingerprint.

Added a detailed Mac migration guide and continuation handoff. The earlier contextual-emotion proposal is saved as a plan; its proposed Phases 17–20 have not been implemented. The private archive and chat/data/credentials remain ignored, not pushed. Native Mac inference, microphone capture and app Handoff still require confirmation on the destination.

Validation: all 159 Python tests, 32 frontend tests, web production build, formatting, Python lint, frozen lock, Bash syntax and PowerShell parsing passed on Windows. Official package metadata was checked for Apple-silicon wheels. These checks do not establish a completed Mac installation or MPS voice-quality approval.

## 20 November 2026 — Selectable male and soft female Telugu voices

Added a Speaking voice selector offering the existing Venkatesh male checkpoint and installed Padmavathi female checkpoint. The male voice remains the default at the same brisk pace. The female option uses a gentler balanced pace, slightly softer synthesis, low-mid warmth, retained articulation presence and mild upper-frequency smoothing. Both use the same concise sentence-gap and edge handling. Selecting a voice loads its defaults, clears the previous preview and labels the new audio/download with the actual generating voice.

Added a two-checkpoint library with separate lazy model caches, per-voice capability/availability metadata, allowlisted request selection and an additive installer flag that preserves the default. Real studio checks returned both requested checkpoints: female greeting 2.972 seconds, two-sentence female sample 4.339 seconds and existing male greeting 1.971 seconds, with finite PCM output and no near-full-scale samples. Sweetness, relaxation and perfect native pronunciation still require listening judgment.

Validation: 154 Python tests, all 32 frontend tests, production build, formatting, Python lint, frozen lock and whitespace checks passed. Per-request tests verify distinct checkpoint selection, each voice's default pace, explicit overrides and useful missing-model errors without a silent voice substitution. See [using both voices and repeatable checks](STANDARD_TELUGU_VOICE.md).

## 20 November 2026 — Faster Telugu and local reference generation

Replaced the old calm slowdown with a configurable brisk default, shorter quiet boundaries and mild warmth/presence equalization. Five real greeting outputs measured 1.907–2.019 seconds; the live studio returned 2.042 seconds. Pace and tone remain independent of mood; WAV metadata reports actual clip duration. Fundamental pitch and the requested words are preserved by the delivery controls, while native pronunciation remains unapproved.

Installed and SHA-verified the public pretrained F5 Open Bible Telugu checkpoint with matching Vocos, added a serialized localhost CUDA worker, quiet-reference-edge cleanup, Telugu-only routing, safe private-key configuration, startup/restart helpers and repeatable setup. Actual saved-reference synthesis and authenticated generated-media playback returned HTTP 200; the resulting greeting measured 2.187 seconds. Independent ASR still missed requested words, so the app labels this voice experimental and does not claim identity or speech-quality acceptance. This is a separately identified pretrained candidate; the earlier scratch model remains unvalidated. No recordings, model weights or secrets are pushed.

Validation: the final complete Python suite passed 150 tests, all 32 frontend tests passed, and the production build, formatting, Python lint, diff whitespace and PowerShell parsing checks passed. Real API checks are recorded separately from voice-quality acceptance. See [the measured result and commands](VOICE_DELIVERY_AND_LOCAL_CLONE.md) for the final validation record and limitations.

## 20 November 2026 — GPU model artifact build

Built an isolated CUDA training environment and profiled the laptop's RTX 3050. Prepared 2,304 public clips (2.2 hours) from 157 corpus speaker groups, with 2,132 eligible training utterances after splits and distinct-reference checks. A newly initialized 4,926,393-parameter model completed 5,000 GPU steps in 23.8 minutes. Added a pinned phonetic frontend, padding-invariant reference encoding, a coarse monotonic text hint, conditioning dropout/guidance, reference-consistency training, mixed precision, gradient accumulation, fixed-seed validation, exclusive run locks and best-checkpoint retention. CUDA resume and fine-tuning were exercised separately without changing the exported model.

Exported a reusable model artifact with configuration, checksum/provenance manifest and model card; added repeatable setup/build/sample/ASR-check scripts. Model lab shows the built artifact and an admin/workspace-scoped preview of actual public-reference research audio. Independent requested-text ASR diagnostics failed on the generated samples; the matched original/vocoder reconstruction remained much more recognizable. The model is explicitly not ready for normal voice use. Hindi, human-like quality, speaker identity and learned emotional speech remain unachieved. Weights, recordings, GPU environment and generated audio stay local. See [the build and measured result](GPU_MODEL_BUILD.md).

Validation: 140 Python tests, 32 frontend tests, production build, formatting, Python lint and PowerShell parsing checks passed. Live studio requests verified the artifact, failed-check label, protected preview and working standard voice. Software checks are separate from the failed speech-quality proxy.

## 20 November 2026 — Neural-vocoder pilot and mood-aware delivery

Prepared 499 public native speech clips at 24 kHz across 64 corpus speaker groups, retaining source/license provenance and speaker/text/audio holdouts. Trained a new randomly initialized 826,237-parameter acoustic pilot for 1,000 CPU steps with 426 training clips, bounded feature caching, streaming normalization and balanced language/speaker sampling. Added the pinned pretrained MIT-licensed BigVGAN-v2 waveform generator and its exact Slaney log-magnitude frontend; old HTK-power checkpoints cannot be silently substituted. Real known-audio reconstruction and the complete acoustic-to-waveform diagnostic ran locally. Neither proves intelligible, identity-preserving human-like speech. Hindi remains untrained.

Added local structured text sentiment, explicit mood overrides, calm fallback, mood-aware stock Telugu delivery and incoming-sentiment guidance for assistant replies. Recorded-voice synthesis reports matching-reference selection or neutral fallback; learned emotional speech is not claimed. Model lab now shows the current pilot, waveform-check record, 15-source catalogue and remaining gaps. All raw recordings, local weights, features and generated samples remain ignored. See [what works, decisions, exact commands and missing requirements](HUMAN_VOICE_AND_MOOD.md).

Validation: 128 tests passed in the complete local Python suite; the final shared-context adjustment passed all 33 sentiment/reasoning checks. All 32 frontend tests, the production build, lint, formatting and frozen lock checks passed. Real local requests verified five-language polarity smoke cases, negative Telugu assistant tone and speech delivery, current Model lab data, known-audio neural reconstruction and the full acoustic-to-vocoder diagnostic. No visual browser inspection or human voice-quality acceptance was performed.

## 20 November 2026 — Scratch training and multilingual Model lab

Added a centrally organized 14-source speech catalogue, public subset downloader with bounded archive ranges, source/license provenance, leakage-aware manifests and a newly initialized 400,545-parameter acoustic model. A real 500-step local run used 78 training clips; the prepared seed contains 119 clips across Telugu, Kannada, Malayalam and Tamil. Checkpoint resumption, local-model fine-tuning and explicitly unvalidated diagnostic inference were exercised. Aggregate evidence is versioned; source audio, private recordings and weights are not. Hindi remains untrained and the diagnostic waveform reconstruction is not a high-fidelity neural vocoder.

The studio's Model lab reports actual local preparation/training status, missing coverage and zero validated cross-language directions. Separate source/output-language routing and a pinned optional pretrained Maya2 Native comparison worker are implemented. The GPU baseline has not run on this laptop; no cloud resources were created. Contract tests across 20 directions do not establish human-like speech or identity preservation. See [training and architecture decisions](TRAINING.md), [dataset choices](../research/DATASETS.md) and [the integrated workflow](MODEL_LAB.md).

Validation: the complete local Python suite passed 107 tests; after tightening streamed archive reads, all 17 dataset/model checks passed, including three additional range checks. All 31 frontend tests, the production build, lint, formatting and frozen lock checks passed. Live studio requests returned HTTP 200 for Model lab and real standard Telugu audio. Visual browser inspection and the GPU comparison were not performed in this session.

## 20 November 2026 — Measured comparison and calmer standard speech

Added local acoustic comparison tooling for pitch, digital loudness, spectral balance, energy-defined quiet intervals and VAD intervals, with private JSON and scientific plots. Used speaker-confirmed words for matched-text comparisons instead of trusting uncertain automatic language detection. Private recordings, individual measurements and listening candidates remain ignored.

Standard speech now offers Calm (default) and Natural delivery, with checkpoint-specific pace settings, softer output, short edge fades and sentence-boundary breathing room without duplicating existing quiet. The development machine selects the public lower-register Venkatesh checkpoint; the original Padmavathi voice can be selected through setup. Settings/capabilities report the actual configured voice. This improves delivery controls without claiming emotion detection or speaker cloning. See [decisions and reproducible analysis](VOICE_DELIVERY.md).

Validation: 71 API tests, 31 frontend tests, production build, Python lint and formatting checks pass. A real request through the running studio returned the lower-register checkpoint with `X-Delivery-Profile: calm`. Private acoustic artifacts are explicitly ignored by Git.

## 20 November 2026 — Local standard Telugu speech

Added a separate standard-voice mode in Playground using CPU Piper and the public Padmavathi Telugu checkpoint. Standard speech needs no speaker profile, recording or IndicF5 worker. The authenticated API returns a transient, downloadable WAV without assigning it to a recorded voice. Settings now distinguish standard speech from voice cloning, and a one-command installer downloads the pinned model, runs an audio smoke check, configures the local path and optionally restarts the API. The user ran this installer successfully; a live studio-proxy request returned real 22,050 Hz audio. See [setup, behavior and attribution](STANDARD_TELUGU_VOICE.md). Voice cloning and the existing cloned-voice assistant path still require their own engine.

Validation: 64 API tests and 30 frontend tests pass, along with the production build, Python lint, frontend formatting and frozen dependency-lock check. Real standard speech returned HTTP 200 with a downloadable WAV; model weights, local samples and secrets remain ignored by Git.

## 20 November 2026 — Preserve original-language transcripts

Explicitly locked recognition to source-language transcription, without LLM rewriting or translation. Upgraded the public CPU checkpoint from Whisper base to large-v3-turbo. Added optional native-script spelling hints and re-transcription of the same audio. Real Telugu checks exposed the engine's 224-token cut-off; a context-bounded decoder adapter and shorter decoding windows retain sentence endings without overflowing the model context. Two public FLEURS clips returned Telugu text with their endings; recognition still contains spelling errors and does not guarantee verbatim word matching. Added five-script pass-through and decoder-budget regression tests. See [recognition details](TRANSCRIPTION.md).

## 19 November 2026 — Physical microphone selection and silence diagnostics

The reported browser recording was a valid 16-second audio container whose decoded samples were all zero. The recorder now prefers a physical microphone (including the available Realtek array) over virtual streaming devices, offers an input selector and a live level meter, and rejects empty/too-short/silent captures before auto-transcription. Recording startup is guarded, chunks are collected during capture, and pending microphone requests are cleaned up on navigation. Valid audio with no signal or recognizable speech returns a normal recognition status with actionable guidance instead of HTTP 422; corrupt/invalid uploads still fail validation. Added SVG and ICO favicons.

Verified with 42 API and 25 frontend tests, production build, live replay of the original silent input, favicon HTTP checks, and an isolated browser recorder test using generated audio only. The generated signal produced a playable non-silent WebM; simulated silence was blocked. No real microphone recording or user permission confirmation was performed by the agent.

## 19 November 2026 — Open the studio without a connection step

Removed the Workspace access panel, Team credential input, Connect/Disconnect controls and initial connection screen. The studio loads voices, languages and engines automatically on page open and reload. The local web server supplies a server-only API credential; no credential is embedded in browser code, browser storage or the static bundle. Direct API authentication remains intact. Foreign-origin, cross-site and unexpected-host requests to the local proxy are denied.

Verified with 20 frontend tests, production build and live automatic-access/direct-API/cross-site checks. The container web proxy has equivalent runtime credential injection; its configuration syntax is checked, while a full container runtime test remains pending the stopped Docker engine.

## 19 November 2026 — Automatic recording transcription

Stopping a microphone recording or selecting an audio file now automatically transcribes it in the selected language and fills an editable Transcript field. Progress, empty-speech errors and retry are explicit. Save waits for recognition, and replacing a recording, changing voice/language or editing the text cancels/ignores stale recognition results. The original audio remains available after recognition failures, allowing manual entry. Existing local ASR is used; there is no new cloud speech dependency.

Verified with 17 frontend tests, 8 transcription/reasoning API tests, production build and an isolated browser UI test using synthetic audio and an explicitly mocked transcript. The browser test confirmed automatic filling and manual correction without changing user voice records or recording the microphone.

## 19 November 2026 — Simplified internal team workflow

Replaced the dashboard and review-heavy enrollment with four focused sections: Voices, Playground, Assistant and Settings. Internal enrollment uses a single speaker-authorization confirmation; it does not require an evidence form, separate reviewer login, or ten listening-trial ratings. Saving a recording now runs audio checks and enables usable references automatically. Draft exports work, new references can be added directly, and advanced details are collapsed. Existing data is preserved. Speech synthesis still requires a configured model worker and a same-language reference.

Verified with 39 API tests, 11 frontend tests, production build and lint/format checks. Desktop and small-screen browser checks confirmed the shorter voice setup and four-section navigation. Existing speaker permission was not approved on the user's behalf.

The prior fix below describes the old reviewed workflow, which remains available through the API with `WORKFLOW_MODE=reviewed`.

## 19 November 2026 — Explain blocked voice actions

A draft voice could offer export and trial generation before consent was verified, causing valid API 403 responses. The studio now disables these actions with visible guidance based on current consent, credential role, selected-language reference QC and TTS configuration. Regular synthesis additionally requires activation. No consent, tenant or role check was removed from the API.

Downloads now display the server's specific error detail instead of replacing it with a generic message. The React DevTools console message remains a normal development-mode notice.

Verification: nine frontend state/error-handling tests and thirteen targeted enrollment/synthesis API tests pass, as do the production frontend build and formatting checks. The new frontend tests also run in GitHub CI. Browser checks confirmed disabled export/trial controls and the pending-verification explanation. Actual speaker verification remains a human step; no consent was supplied or approved by the agent.
