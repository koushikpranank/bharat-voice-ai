# Phase delivery ledger

Each phase has a separate commit and annotated tag. `git log --oneline --decorate` shows what was committed; `git ls-remote --tags origin` confirms what reached GitHub. Tags mark implementation snapshots, not acceptance of model or release gates.

## Phase 0 — Feasibility baseline
Requirements preserved, model registry, hardware inspection, metadata inventory tool, architecture decisions, and this ledger. Acceptance gate OPEN: authorized reference, model access, five-language STT/TTS, licenses and timings still require evidence.

## Phase 1 — Core
Implemented: API health/auth/languages/metrics, shared SQLAlchemy metadata, Alembic bootstrap migration, encrypted local/S3 storage abstraction, role credentials, provider protocols, pinned dependencies and CI. Verified core API contracts locally (3 tests). PostgreSQL/S3 runtime validation remains pending Docker availability.

## Phase 2 — Enrollment
Implemented: React/Tailwind studio shell and enrollment UI, microphone/file capture, explicit consent and independent review, exact transcripts, FFmpeg decode, QC, optional Silero/Librosa analysis, encrypted references, export/revoke/delete. Four enrollment/security tests passed. Basic analysis accurately labels RMS fallback and unavailable alignment/identity measurements. Real speaker enrollment remains pending.

## Phase 3 — Voice synthesis
Implemented: authenticated resident IndicF5 worker, pinned checkpoint/source settings, same-language/style reference selection, held-out trial generation, human rating records, activation gate, private expiring playback and speech playground. Seven synthesis tests passed across five locales using explicitly labeled test-only audio. Actual IndicF5 execution, voice identity and naturalness remain blocked on gated model access and a consented speaker; the worker image is not yet hardware-validated.

## Phase 4 — Speech and reasoning
Implemented: CPU faster-whisper adapter with pinned local snapshot, digest-checked Ollama adapter, explicit language routing, read-only tenant knowledge tool allowlist, independent STT/text-preview endpoints, and conversation-route foundation. Eight speech/reasoning tests passed. Public development ASR and Qwen3 1.7B downloaded locally; Telugu is the first validation target. Operational smoke results are tracked separately from accuracy and native-language quality.

## Phase 5 — Conversation
Implemented: complete-turn STT → LLM → authorized-reference TTS orchestration, short-lived session memory, authenticated binary-audio/text WebSocket events, one-use 30-second tickets, origin checks, playback and interruption, and stage/request timing. Four session tests passed, including in-flight output cancellation and ticket replay denial. Browser has an independent text/ASR preview while voice activation is blocked. No claim of model-level streaming, automatic VAD turn-taking, WebRTC or the 300 ms real-device interruption target.

## Phase 6 — Quality tooling
Implemented: Unicode-safe conservative normalization, quality-ranked same-language/style references, per-selected-reference trial gates, encrypted expected trial text for pronunciation review, ten draft held-out sentences for each language, WER/CER and latency benchmark CLI, blinded human-rating scorer and missing-language handling. No fixed language speed rules. Human-rated improvement, pitch-control research, first-audible timing and natural phrase joins remain unproven; this phase supplies measurement tooling, not a quality-pass claim.

## Phase 7 — Pilot operations
Implemented: tenant admission locks, configurable quotas, Redis-capable rate limits, bounded HTTP/audio ingress, consent recheck after inference, retention/retry maintenance, audit metadata, loopback local launch script, development Compose with PostgreSQL/MinIO/Redis, isolated worker image, authenticated Prometheus scrape example, security and operations runbooks. Five additional security tests pass (32 total). React source is formatted; CI builds both API and web. Docker runtime, production identities, immutable audit export, GPU queue/scale, cloud deployment and five-session hardware stress are not validated or deployed.

## Phase 8 — Release decision
Implemented: delivery/readiness report, browser screenshots, final reviewer-evidence inspection, API schema export and verification artifacts. The release decision is **NO-GO / evidence pending**, not production approval. Final CI verifies 33 API cases and the web build/audit. Native-speaker panels, identity, MOS, pronunciation, real latency and five-session GPU stress results remain required before release.

## Phase 11 — Multilingual training foundation
Implemented a central 14-source catalogue with access and license distinctions, bounded public-corpus acquisition, provenance and speaker/text/audio separation, a newly initialized reference-conditioned acoustic model, resumable training and checkpoint fine-tuning. A real CPU run completed 500 steps on 78 training clips from a 119-clip, four-language public seed. This verifies training mechanics, not intelligibility, naturalness or cross-language identity. Hindi and the high-fidelity waveform generator remain missing. Data and weights stay local. Tag: `phase-11-multilingual-training-foundation`.

## Phase 12 — Model lab and cross-language integration
Implemented the read-only Model lab, explicit reference/output-language contracts, and a pinned optional Maya2 Native GPU comparison worker. The API contract is tested for all 20 directed language pairs; zero directions have passed real voice-quality acceptance. The pretrained comparison has not run on this 4 GB GPU and no paid compute was provisioned. Current standard Telugu speech remains usable. See [the working guide and remaining requirements](MODEL_LAB.md). Tag: `phase-12-cross-language-model-lab`.

## Phase 13 — Neural waveform synthesis and mood-aware delivery
Implemented and exercised the compatible 24 kHz neural-vocoder pilot, a larger 499-clip public corpus, bounded-memory feature loading and language/speaker-balanced training. The new acoustic model completed 1,000 CPU steps; the waveform generator uses separately identified pretrained NVIDIA weights. Added local text sentiment, manual mood controls, gentle stock-voice delivery and assistant tone guidance, with uncertainty/unavailability fallback. No real cross-language identity, expressive naturalness or human-like acceptance has passed. See [working details and requirements](HUMAN_VOICE_AND_MOOD.md). Tag: `phase-13-neural-voice-and-mood`.

## Phase 14 — GPU model artifact build
Implemented and ran a larger phonetic acoustic model on the existing laptop GPU, expanded public training data, exported a reusable model package, exercised GPU resumption/fine-tuning and exposed an admin-scoped research preview. The 5,000-step model exists locally; independent requested-text diagnostics failed, so human-like voice acceptance remains open. Exact files, commands and results are in [the GPU build guide](GPU_MODEL_BUILD.md). Tag: `phase-14-gpu-model-build`.

## Pushed implementation snapshots
- Phase 0 — `3038099`: requirements, model feasibility and decisions.
- Phase 1 — `64d76cd`: core API, database, encryption, migrations and CI.
- Phase 2 — `3a7192f`: studio and consent/audio enrollment lifecycle.
- Phase 3 — `7c9defc`: TTS worker integration, reference selection, trials and activation.
- Phase 4 — `b21e007`: local ASR/LLM setup and language/tool routing. Its historical CI found a missing settings field; the dependent change was included in Phase 5 and current CI is green.
- Phase 5 — `339cceb`: conversation UI, cancellation/security contracts and local smoke evidence.
- Phase 6 — `2138621`: selected-reference gates, evaluation packs, benchmark and panel tools.
- Phase 7 — `c975457`: security, retention, patched dependencies, Compose and operations docs.
- Phase 8 — tag `phase-8`: final handoff, reviewer evidence inspection, screenshots, schema and readiness evidence. See the tag for its immutable commit SHA.
- Phase 11 — `9c91656`, tag `phase-11-multilingual-training-foundation`: public data preparation and real scratch-training foundation.
- Phase 12 — tag `phase-12-cross-language-model-lab`: studio integration, explicit cross-language contracts and optional GPU comparison worker. See the tag for its immutable commit SHA.
- Phase 13 — tag `phase-13-neural-voice-and-mood`: compatible neural-vocoder pilot, larger public data, bounded training memory and mood-aware speech/assistant behavior.
- Phase 14 — tag `phase-14-gpu-model-build`: real GPU training, exported artifact, research preview and independent speech diagnostics; voice-quality acceptance failed/pending.
- Phase 15 — tag `phase-15-fast-telugu-and-local-reference`: measured two-second stock delivery, independent pace/tone controls, pinned local Telugu reference-model inference, private worker startup/configuration and end-to-end generated-media playback. The clone's word-accuracy proxy failed and speaker similarity remains unvalidated; it is labeled experimental. See [measurements, decisions and repeatable setup](VOICE_DELIVERY_AND_LOCAL_CLONE.md).
- Phase 16 — tag `phase-16-selectable-telugu-voices`: selectable Venkatesh male and Padmavathi female checkpoints, separate defaults/caches, gentler female tone, accurate output labels and additive setup. See [using both voices](STANDARD_TELUGU_VOICE.md).

All tags are annotated. No private recordings, credentials, local model weights or generated audio are pushed. Phase tags are implementation milestones; model/release acceptance remains explicitly open.
