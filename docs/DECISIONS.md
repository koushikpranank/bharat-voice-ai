# Engineering decisions

## ADR 001 — Separate implementation and release evidence
The supplied guide is the requirements baseline, not evidence that a model works. Build software increments with automated contract tests; leave Phase 0 and later model/quality gates blocked until measured on authorized recordings. No fabricated audio, scores, latency claims, or language readiness.

## ADR 002 — FastAPI modular monolith, independent inference workers
Python matches the audio ecosystem. Keep enrollment, language, prosody, and orchestration modules separate without premature microservice overhead. Warm TTS workers expose an authenticated HTTP contract; expensive inference is not loaded in the gateway. The development laptop has an RTX 3050 with 4 GB VRAM; concurrent residency of all models is not established.

## ADR 003 — SQLite locally, PostgreSQL in Compose
Use SQLAlchemy with the same schema, explicit Alembic migrations, and tenant predicates on every asset query. SQLite enables local verification while Docker Desktop is stopped. PostgreSQL is the deployment path; production forbids SQLite.

## ADR 004 — Application-encrypted media
Encrypt media before filesystem or S3 storage with a server-held Fernet key. Original recordings and generated media have separate records. Serve through authenticated API reads with live consent checks; never expose bucket keys as public URLs. This trades direct CDN playback for immediate revocation in the pilot.

## ADR 005 — Explicit consent and independent review
Speaker attestation and reviewer verification are separate actions. Ten human-reviewed held-out trials per reference language precede activation. Tests inject providers; the application never substitutes tones or browser voices for an unavailable registered voice.

## ADR 006 — Push-to-talk and interruptible prototype first
WebSocket events coordinate complete utterances and cancellation. They do not imply model-level streaming or production WebRTC support. Cancellation stops delivery and browser playback; a non-preemptible model may finish on its worker. LiveKit/WebRTC remains gated on pilot evidence.

## ADR 007 — Conservative normalization
Unicode NFC and whitespace cleanup are safe initial transforms. Preserve names, numbers, and mixed English rather than guessing pronunciations. Locale-specific pronunciation rules need reviewed golden packs; no language-wide speed rules.

## ADR 008 — No automatic checkpoint execution
IndicF5 uses upstream custom model code. The worker requires an exact revision and an explicit remote-code review setting. Model licenses, dependencies, data provenance, voice rights, and terms require separate review before commercial release.

## ADR 009 — Telugu-first validation and CPU-friendly development
The user selected Telugu first and confirmed no gated model access or GPU server. Install a pinned public Whisper base ASR snapshot and Qwen3 1.7B through the existing Ollama installation as development candidates. The smaller LLM reduces hardware pressure, but may not meet target-language quality. Text/STT previews remain useful while cloned TTS is blocked; they never claim to be a cloned voice. Real release evidence remains required for all five locales.

## ADR 010 — Archived MinIO is a development fixture only
The original prebuilt MinIO image lookup failed. The official source now states the community repository is archived/unmaintained and source-only. Compose therefore uses an immutable historical source build only for isolated local S3 compatibility testing. It is not the recommended production store. A maintained private S3-compatible service, current security review and applicable license review are mandatory before deployment. No legacy storage image is presented as production-ready.

## ADR 011 — Internal workflow replaces the multi-stage reviewer experience
The user requested a cleaner, less restricted internal-only tool. Default to internal mode, with one speaker-authorization confirmation, automatic audio checks/activation and exports available for drafts. Remove the separate reviewer credential requirement and ten-trial quota from this path. Keep explicit user confirmation (never auto-approve existing speakers), private access, encryption and withdrawal/deletion. The reviewed API workflow remains opt-in for integrations; it does not dictate the internal studio UX. Audio usability and commercial voice-quality validation remain separate concepts.

## ADR 012 — Automatic local workspace access through the server
The user asked to remove the manual credential/connection step. Keep API bearer authentication and move the workspace credential to the local web proxy. The React client loads its data automatically without receiving that credential. Bind the studio to loopback, deny foreign hosts/origins and cross-site requests, and require explicit key selection when multiple admin accounts are configured. Nginx uses a runtime-only configuration template for the same behavior in the local Compose topology. This deliberately serves one configured workspace; it does not establish per-person identity or replace an access layer for network hosting.

## ADR 013 — Original-language recognition with a larger public checkpoint
The user reported English output and incorrect wording and requested the actual regional-language transcript. The earlier recognizer used Whisper's default transcription task, so the report alone does not establish that translation was enabled. Explicitly select `task=transcribe`, retain the chosen source-language token, and never translate, transliterate or run the transcript through an LLM. Do not auto-detect each segment: a short English greeting can otherwise select the wrong language for regional speech. Upgrade the public local checkpoint from base to multilingual large-v3-turbo, using CPU int8 on this machine; this costs download size and processing time but avoids gated access and cloud credentials. Use beam search at temperature zero and disable previous-window text conditioning to limit repeated/hallucinated continuations. Optional spelling hints bias recognition without replacing text. Reject English-only checkpoints. Native script and mixed words pass through unchanged, but perfect word matching and exact mixed-language orthography still require listening, corrections and real speaker evaluation.

## ADR 014 — Separate local standard speech from voice cloning
The user explicitly selected a smaller standard Telugu voice to remove the IndicF5 dependency for basic speech generation. Use Piper on CPU with the public, pinned Padmavathi ONNX checkpoint, keeping text local and avoiding gated access, GPU setup or a paid API. Provide a distinct standard-speech API and Playground mode that need no personal reference. Return transient WAV audio directly and preserve its actual sample rate. Do not silently use a standard voice for a cloning request or attach standard audio to a speaker identity. Keep cloning and standard readiness separate, retain trainer/dataset attribution, and document the optional runtime's GPL terms and pending commercial review. Other languages and cloned-voice conversations continue using their configured model path.

## ADR 015 — Measure matched text and adjust delivery without claiming emotional inference
Compare source and generated clips locally, then use speaker-confirmed matching words to assess pace. Keep individual voice measurements and audio private. Choose a naturally lower-register stock checkpoint instead of a large pitch shift when register is the main mismatch. Tune pace per checkpoint, preserve typed words, soften level and add only missing quiet space at sentence boundaries. Expose a reversible Calm/Natural choice. Do not equate median pitch with identity, silence with an emotional state, politeness with filler, or slower speech with emotional intelligence. Treat pronunciation, warmth and naturalness as listening judgments requiring native-speaker feedback.

## ADR 016 — Own scratch-training track and a separately identified pretrained baseline
The new request explicitly extends the earlier MVP scope to foundation-model research and cross-language cloning. Build and exercise a newly initialized acoustic model, centralize real speech provenance and split before training. Use a small CPU run to verify mechanics without relabeling it as human-like speech. Keep the current stock voice independent. Prepare a compatible pretrained baseline for efficient quality comparison on suitable hardware, and never call those weights our scratch training. Catalogue gated and restricted data accurately rather than bypassing their original conditions or assuming downstream licenses supersede them.

## ADR 017 — Explicit cross-language research routing and evidence-based promotion
Keep target and reference languages separate and preserve reference transcripts. The ordinary route retains same-language selection. Enable cross-language reference selection only through an explicit experimental request and compatible worker configuration. Test all ordered language-pair contracts, while keeping actual voice-quality acceptance at zero until real evaluation is supplied. A small checkpoint, declining training loss or edited run metadata does not enable a production clone. Training progress is visible through an admin/workspace-scoped read-only Model lab; expensive jobs remain explicit CLI operations.

## ADR 018 — Use a trained waveform generator with exactly matching features
The original Griffin-Lim diagnostic cannot establish high-fidelity speech. Add pinned MIT-licensed BigVGAN-v2, verify its public checkpoint, and separately check known-audio reconstruction. Train new random acoustic weights on the generator's exact 24 kHz Slaney log-magnitude frontend; refuse legacy HTK-power features. Keep the pretrained origin explicit. Reusing the waveform generator closes one practical gap without claiming it fixes pronunciation or speaker identity. A bounded feature cache, streaming normalization and balanced language/speaker sampling support larger corpora within finite RAM; distributed/full-scale training is still unimplemented.

## ADR 019 — Text sentiment is editable delivery guidance
Classify text polarity locally using the existing pinned language model and a strict JSON schema. Do not rewrite the text or treat the label as the person's emotional state or calibrated confidence. Keep manual overrides, a calm uncertainty/unavailability fallback, and explicit metadata. Apply conservative pace/volume/pause controls to the stock voice; choose an approved style reference for cloning and report a neutral fallback. Guide assistant tone from incoming text rather than the generated reply. Learned emotional speech still requires expressive training audio and native listening evidence. Keep IndicSentiment separate from speech training and resolve its original terms before importing it.

## ADR 020 — Profile and use the existing GPU in an isolated environment
The laptop can train a small acoustic network even though it does not satisfy the larger comparison worker's runtime profile. Preserve the studio environment and install official CUDA PyTorch separately. Profile maximum context first, bound GPU allocation and retain actual compute metadata. Use shared phonetic symbols, a coarse monotonic text hint and explicit conditioning guidance as research improvements, not proof of native pronunciation. Track exact source fingerprints, deterministic validation, run locks, resumption and immutable exported weights for further training.

## ADR 021 — Export an inspectable candidate and publish failed speech diagnostics
A completed optimization run may still fail speech generation. Package its weights/config/checksum separately from production readiness, compare original recordings and generated speech with independent ASR, and retain rates above 100% when insertions occur. Test the waveform generator with matched known speech before attributing the failure. The current result points to acoustic-generation/training, while identity and emotional naturalness remain unvalidated. Expose a protected research preview with the failed requested-text notice; do not replace the normal voice route or hide the failure behind a green software CI result.

## ADR 022 — Separate requested pace from mood and preserve pitch
The user wants a deeper voice and a roughly two-second Telugu greeting. Remove the earlier calm slowdown, bound quiet edges conservatively and calibrate a configurable brisk rate against actual generated WAVs. Apply mild spectral warmth and presence without resampling or shifting fundamental pitch. Mood can choose softer delivery and pauses while explicit pace/tone remain independent. Measure actual clip length separately from inference latency; neither proves native pronunciation.

## ADR 023 — Exercise a laptop-sized public reference model without claiming quality acceptance
The original cloning route had no connected engine. Use the public, pinned Open Bible Telugu F5 checkpoint with its matching Vocos frontend/vocoder, CPU-mapped EMA loading and serialized CUDA inference. Keep the pretrained origin, Telugu-only scope and license attribution explicit. Test actual saved references, media storage and playback; keep experimental labels when independent recognition misses words and identity listening remains pending. Do not substitute stock speech, replay the reference or describe our failed scratch checkpoint as a successful clone. The setup/run scripts keep weights and credentials local and avoid duplicate workers during startup.

## ADR 024 — Offer two real stock checkpoints with independent delivery defaults
The user wants the existing male voice alongside a softer, fuller female option. Reuse the already installed Padmavathi Telugu checkpoint and expose explicit per-request selection, separate lazy caches and per-option availability. Preserve the male default and its 1.4 pace. Give the female option a 1.15 pace, slightly reduced synthesis noise/level, mild warmth/presence and restrained upper-frequency smoothing. Keep the shared concise pause handling and fundamental pitch. Changing a selection resets its pace/tone and clears the old preview so an earlier clip cannot be mislabeled. An additive installer option registers another checkpoint without changing the default. Native pronunciation and perceived sweetness/relaxation remain listening judgments.
