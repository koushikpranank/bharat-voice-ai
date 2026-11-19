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
Planned: automated verification evidence and honest readiness report. Native-speaker panels, identity, MOS, pronunciation, real latency and five-session GPU stress results remain required before release.
