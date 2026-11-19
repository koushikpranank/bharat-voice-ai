# Bharat Voice AI — Requirements & Implementation Plan

**Document type:** Software Requirements Specification (SRS) + Engineering Build Plan  
**Version:** 1.0  
**Prepared:** 19 November 2026  
**Status:** Architecture and implementation baseline; models and performance must be validated before commercial release

> **Project definition:** Build a self-hosted, commercially deployable, multilingual Indian-language conversational AI platform that registers a consenting speaker's voice and uses that voice to produce natural, expressive responses from an STT → LLM → TTS agent. Initial languages: Telugu, Hindi, Tamil, Kannada and Malayalam.

---

## 1. Executive Summary

The product has **two main production pipelines** and **one cross-cutting quality system**:

1. **Voice Enrollment Pipeline:** Speaker permission → guided recordings → audio preprocessing → voice activity detection → acoustic/word-timing analysis → select high-quality references → store reusable voice profile → test clone.
2. **Real-Time Conversation Pipeline:** Incoming customer audio → VAD/turn detection → speech recognition → language routing → LLM and business tools → speech-friendly text/prosody planning → voice-conditioned TTS → low-latency playback.
3. **Evaluation & Optimization:** Measure voice identity, pronunciation, language fidelity, prosody, response latency, interruptions, safety, cost and reliability. Improve or replace components based on evidence.

**Important:** Enrollment does **not** automatically train a new voice model. For the MVP, IndicF5 uses reference audio plus its exact transcript during synthesis; our saved *voice profile* stores those inputs and additional analysis. Speaker fine-tuning is a later, optional research milestone.

## 2. Aim and Objectives

### 2.1 Primary aim

Deliver a reliable platform that can **understand speech in five Indian languages and respond in the same language or another configured language using an authorized, recognizable, natural-sounding cloned voice**, with conversationally appropriate pacing and minimal perceived delay.

### 2.2 Measurable objectives

| ID | Objective | How success will be demonstrated |
|---|---|---|
| OBJ-01 | Five-language coverage | Hindi (`hi-IN`), Telugu (`te-IN`), Tamil (`ta-IN`), Kannada (`kn-IN`) and Malayalam (`ml-IN`) pass independent test suites |
| OBJ-02 | Authorized voice enrollment | Recordings, verified transcripts, consent evidence and profile lifecycle stored correctly |
| OBJ-03 | Voice similarity | Listener tests recognize target speaker; calibrated speaker-embedding comparisons corroborate results |
| OBJ-04 | Human-like speech | Native-speaker listener rating target ≥ 4.3/5 for naturalness on test set; not a baseline claim |
| OBJ-05 | Accurate pronunciation | Human-reviewed test word accuracy target ≥ 98% in controlled evaluation, including names and numbers |
| OBJ-06 | Conversational intelligence | Agent uses tools, maintains context, avoids inventing business data and returns fluent target-language replies |
| OBJ-07 | Low perceived latency | Aspirational median end-of-turn → first audible speech ≤ 1.2s, P95 ≤ 2.5s; depends on benchmarked hardware/model |
| OBJ-08 | Interruptible conversation | Stop playback within 300ms of a *confirmed* barge-in in pilot tests |
| OBJ-09 | Extensibility | Add a new language through configuration + models + test packs rather than rewriting business logic |
| OBJ-10 | Commercial readiness | Exact checkpoint/dependency licenses, speaker rights, security, retention and abuse controls reviewed |

### 2.3 Product principles

- **Speaker identity ≠ language ≠ delivery style.** Preserve the identity, adapt pronunciation to language, choose prosody based on meaning and reference habits.
- **Never hardcode one language as inherently fast or slow.** Pace is speaker-, utterance-, context- and language-dependent. Measure it.
- **Do not copy every recorded hesitation.** Reproduce appropriate naturalness, not flaws or arbitrary silence.
- **Measure before optimizing.** A natural offline sample is not proof of realtime suitability.
- **Modular providers.** STT, LLM, TTS, language-ID and aligners are replaceable.

## 3. Scope

### In scope — initial MVP

- Consent-based registration of a voice with guided scripts in one or more launch languages.
- Audio validation, resampling and quality checks; VAD segments; pitch and energy analysis; reference selection.
- Store exact recording/transcript pairs and per-language/per-style voice metadata.
- Generate speech with baseline IndicF5 in the registered voice for **same-language** reference synthesis.
- Transcribe microphone audio in all five languages; manual language override and automatic language selection when reliable.
- LLM responses with configurable target language, short speech-friendly phrasing, conversation memory and trusted business tools.
- Push-to-talk end-to-end demo, then streamed sessions, turn-taking and interruption support.
- Instrumentation and language-specific test reports.

### Later scope — after gates pass

- Cross-language identity preservation (e.g., Telugu reference → Malayalam output); requires explicit testing.
- Speaker-specific model adaptation/fine-tuning using licensed data and a verified training path.
- Fine-grained learned prosody controls, phoneme duration and emotion conditioning.
- Telephony adapters, billing, multi-tenant SLA, auto-scaling and hundreds of concurrent users.

### Out of scope for initial MVP

- Guaranteed identical voice reconstruction from seconds of recording.
- Guaranteed native accent in a language the enrolled speaker does not speak.
- Perfect word-by-word pitch/pause control via native IndicF5 parameters (not documented).
- Unverified cloning of a third party, celebrity or customer caller without explicit permission.
- Training a new multilingual foundation model from scratch.

## 4. Language Support Contract

| Language | Locale | Native script | Required checks |
|---|---|---|---|
| Hindi | `hi-IN` | Devanagari | Schwa behavior, aspiration, numbers, English names |
| Telugu | `te-IN` | Telugu | Vowel length, consonants, conversational Telugu, mixed English |
| Tamil | `ta-IN` | Tamil | Spoken vs written Tamil, vowel lengths, regional vocabulary |
| Kannada | `kn-IN` | Kannada | Long vowels, natural articulation, code-switching |
| Malayalam | `ml-IN` | Malayalam | Consonant clusters, natural phrase flow, regional pronunciation |

Every audio, transcription, reference and response must carry `language_code`. Separate `detected_input_language`, `requested_output_language`, `reference_language` and `speaker_id` fields. Do not infer the registered voice from the customer's voice. Default response language: follow user; allow configured language selection. For mixed speech, preserve entities and explicitly normalize only when needed.

## 5. End-to-End Architecture

```mermaid
flowchart TD
    subgraph A[Pipeline A — Voice Enrollment]
        A1[Speaker consent & verification] --> A2[Guided recordings + exact transcripts]
        A2 --> A3[FFmpeg quality checks / preserved master]
        A3 --> A4[Silero VAD]
        A3 --> A5[Librosa acoustic features]
        A3 --> A6[Forced alignment where validated]
        A3 --> A7[Speaker embedding / reference QA]
        A4 --> A8[Voice profile builder]
        A5 --> A8
        A6 --> A8
        A7 --> A8
        A8 --> A9[(Postgres + encrypted audio storage)]
    end
    subgraph B[Pipeline B — Live Conversation]
        B1[Microphone / call audio] --> B2[Streaming VAD + turn detector]
        B2 --> B3[Language ID + STT]
        B3 --> B4[Multilingual LLM + authorized business tools]
        B4 --> B5[Text normalization + prosody plan]
        B5 --> B6[TTS engine adapter / IndicF5 baseline]
        B6 --> B7[Audio queue / playback / barge-in]
    end
    A9 -->|Authorized reference audio + transcript| B6
    B7 --> B1
    subgraph C[Quality & Operations]
        C1[Metrics, human ratings, speaker similarity, per-language QA]
        C2[Security, audit, consent revocation, model registry]
    end
    B6 --> C1
    B3 --> C1
    A9 --> C2
```

### 5.1 Architecture separation

| System | When it runs | Main output |
|---|---|---|
| Enrollment | At voice creation or update | Stored voice profile, selected references, QA report |
| Live STT + LLM + TTS | Every customer conversation | Spoken answer |
| Offline analysis/evaluation | Enrollment, periodic benchmarking | Quality data, optimization decisions |
| Model training/fine-tuning | Optional later | Separately versioned speaker adaptation, if supported |

## 6. Pipeline A — Detailed Voice Creation

### 6.1 A1: Speaker permission and enrollment

1. Create a speaker account; verify authorized speaker's control of the recording process.
2. Present an explicit consent statement covering commercial synthetic voice generation, use scope, retention, withdrawal and third-party agent access.
3. Capture the consent version, timestamp and verification evidence; deny synthesis before verification.
4. Offer `delete voice` and `revoke consent` actions and make them effective across cache, storage and jobs.

### 6.2 A2: Recording design

- Guided prompts spanning neutral, calm, friendly, questioning, reassuring and informative speech.
- Sentences with short/long vowels, common consonants, names, numbers, dates, punctuation and code-switching.
- Start with 10–20 high-quality scripted sentences per speaking language; do not assume this guarantees quality.
- Collect a few **clean 8–15 second** reference candidates for initial zero-shot trials; store longer recordings for style selection and potential adaptation.
- Prefer 48kHz or 44.1kHz mono master recordings at acquisition where feasible; derive model-required sample-rate copies.
- Ask the speaker to speak naturally rather than exaggerating emotion; use consistent room/microphone/distance.
- Capture the **exact transcript** of each reference. Correct mistakes before synthesis.

### 6.3 A3: Audio preprocessing — FFmpeg, SoundFile

- Decode browser audio into lossless master WAV/FLAC; validate duration, clipping, channel count, sample rate and corruption.
- Produce a separate 16kHz mono copy where required for Silero VAD and STT; retain the original/high-quality reference.
- Remove only unusable lead/trailing silence; **preserve meaningful internal pauses**. Avoid aggressive denoising that alters timbre.
- Mark noisy, clipped, multiple-speaker or excessively quiet clips for re-recording.

### 6.4 A4: Detect speech and silence — Silero VAD

- Input: 8 or 16kHz supported audio copy, thresholds and frame/window policy.
- Output: timestamps of probable speech regions.
- Derive candidate intervals between regions; reject non-speech tails and long gaps.
- VAD does **not** identify words, measure emotion or prove who is speaking.

### 6.5 A5: Acoustic measurements — Librosa

- Extract time-varying F0 and voiced/unvoiced confidence, using `pyin` or a benchmarked alternative.
- Calculate RMS energy contour, pitch percentiles, voiced-rate, clip duration and approximate syllable/word rate where timing data exists.
- Report pause-duration distribution from VAD + alignment, not a single universal pause constant.
- Normalize analysis for recording level; distinguish microphone gain from vocal effort.
- Store measurements as **descriptors/QA signals**, not as imagined native IndicF5 controls.

### 6.6 A6: Forced alignment — selected per-language model

- Inputs: clean audio and confirmed transcript.
- Outputs: word/phoneme or segment time boundaries, confidence and unsupported-word flags.
- Validate candidate aligners **individually for hi/te/ta/kn/ml**. Some available toolchains do not have default accurate models for every language.
- If a language has no verified aligner, store segment boundaries and mark alignment as `unavailable`; **do not invent word timestamps**.
- Use alignments to estimate phrasing, speech rate and pause locations.

### 6.7 A7: Speaker similarity and reference choice

- Evaluate ECAPA-TDNN or another commercially licensed speaker embedding model; verify license/checkpoint separately.
- Reject clips with multiple speakers or mismatched voice profile; speaker embeddings aid QA but are not authentication by themselves.
- Choose highest-quality recordings **per language and style**, with an exact transcript and quality metadata.
- Include neutral reference first; store calm/friendly/empathetic variants when available.

### 6.8 A8: Voice Profile Builder

Example **metadata** (not a native IndicF5 input object):

```json
{
  "voice_id": "v_001",
  "owner_id": "tenant_01",
  "consent_status": "verified",
  "supported_reference_languages": ["te-IN", "hi-IN"],
  "references": [
    {"audio_id": "a_te_calm_01", "language": "te-IN", "style": "calm", "transcript_id": "t_101", "quality_approved": true},
    {"audio_id": "a_hi_neutral_01", "language": "hi-IN", "style": "neutral", "transcript_id": "t_102", "quality_approved": true}
  ],
  "features_version": "acoustic_v1",
  "tts_model": "indicf5_pinned_checkpoint",
  "state": "active"
}
```

Create/read/update/deactivate a profile; keep reference audio private. For model inference, retrieve an authorized reference clip and its transcript. A profile is **not** a new model checkpoint. Version profiles and adaptations separately.

### 6.9 A9: Trial synthesis before activation

- Generate at least 10 held-out sentences per registered language.
- Human-review sound identity, pronunciation, naturalness, question intonation, pauses, accent and artifacts.
- Approve the profile only if basic gates pass; otherwise request rerecording or different reference selection.
- Cross-language voice cloning is a separate **experimental capability** requiring independent identity and pronunciation scores.

## 7. Pipeline B — Detailed Conversation Flow

1. **Audio ingress:** Browser/mobile/phone connects with authenticated session; receive audio frames over WebRTC (preferred for live browser audio) or WebSocket (prototype/internal).
2. **VAD & turn detection:** Determine probable active speech; track whether the user finished a thought, not merely whether a short silence happened.
3. **Language route:** Use configured language first when provided; otherwise apply tested audio-language identification, with confidence threshold and manual correction.
4. **STT:** Stream/incrementally transcribe speech with selected IndicConformer or faster-whisper adapter. Keep partial text provisional and commit stable final transcript.
5. **LLM:** Prompt for accurate, concise conversational language; supply conversation memory and authorized business tools. Never invent transaction or appointment facts.
6. **Output language:** Follow speaker's chosen/detected language unless tenant sets another one; preserve names, numbers and code-switching appropriately.
7. **Text normalization:** Speak dates, currencies, IDs, abbreviations and product names clearly using per-language rules. Preserve meaning.
8. **Prosody planner:** Select target delivery (calm/friendly/empathetic), matching reference variant, phrase boundaries, and conservative pause guidance.
9. **TTS adapter:** IndicF5 receives new text, saved reference audio path and verified reference transcript; produce audio in selected output language. Load model once per worker, not each request.
10. **Playback:** Buffer playable chunks (if available via adapter), deliver frames; monitor interruption and cancel queued audio.
11. **Instrumentation:** Capture timestamps, errors, selected language, TTS model/version, voice profile, latency and audio integrity. Avoid logging raw private speech by default.

**Caveat:** IndicF5's documented inference returns generated audio. Treat *true low-latency audio streaming* and precise prosody controls as **unverified** until benchmarked. Phrase-chunk synthesis is a workaround that can introduce discontinuity. Keep TTS replaceable.

## 8. Prosody and Naturalness Requirements

### 8.1 Acoustic identity vs delivery

- **Timbre:** The unique speaker sound; conditioned by reference audio and evaluated with listeners + embeddings.
- **Pitch contour:** Time-varying intonation, not just mean Hz.
- **Rhythm:** Duration of syllables/words, phrasing and emphasis.
- **Pauses:** Phrase boundaries and conversational timing; not blindly copy silence from reference.
- **Style:** Calm, friendly, empathetic, serious; selectable from suitable reference recordings.
- **Accent:** Speaker's real accent and target language phonology. Cross-language accent may need additional recordings.

### 8.2 Versioned prosody implementation

- **V1 — Reference-guided:** Choose best same-language neutral/style reference; use natural punctuation and full-clause inference; allow only gentle end-of-phrase spacing.
- **V2 — Phrase-aware:** Text-aware chunking plus optional short contextual pauses, careful joins/fades; avoid editing internal phonemes or pitch indiscriminately.
- **V3 — Learned controllable prosody (R&D):** Collect licensed prosody-labelled speech; evaluate architectures supporting duration, pitch or style conditioning; train or fine-tune only after legal and quality review.

**Do not add fixed rules such as “Malayalam = faster than Telugu.”** Derive per-speaker/per-language defaults empirically and let conversation context adjust them. Incorrect automatic global speed normalization can make speech unnatural.

### 8.3 Prosody quality test cases

- Calm greeting, empathetic apology, question, date/number readout, longer explanation, polite follow-up, mixed-language entity, difficult proper name.
- Compare recorded and generated pitch distributions and phrase timings **without expecting identical contours for different sentences**.
- Judge appropriateness with human raters; prefer natural connected speech over mechanically precise pauses.

## 9. Technology Stack and Interfaces

| Layer | Baseline | Notes |
|---|---|---|
| Frontend | React + TypeScript + Tailwind | Recording, consent, voice studio, agent demo |
| Backend API | Python 3.10+ compatible environment + FastAPI + Pydantic | Version-pinned, authenticated APIs |
| Audio tools | FFmpeg, SoundFile | Preserve master + derive required formats |
| Voice activity | Silero VAD | Speech/silence boundaries; also useful in live orchestration |
| Acoustic analysis | Librosa + NumPy | F0, energy, time series; optional pyworld research |
| Forced alignment | Per-language validated model / WhisperX where supported | Validate actual default/model choice and accuracy; fallback to segments |
| Speaker embedding | Commercially licensed ECAPA-TDNN-equivalent | Similarity evaluation and reference QC, not proof of authorization |
| TTS | AI4Bharat IndicF5 | Reference-conditioned multilingual baseline; measure inference speed |
| STT | AI4Bharat IndicConformer multilingual | Five languages; compare faster-whisper for noisy/mixed speech |
| LLM | Selected commercially permitted multilingual instruct model | Evaluate Hindi, Telugu, Tamil, Kannada, Malayalam reasoning and tool calls |
| LLM serving | Ollama for dev; vLLM if compatible for GPU prod | Stream text, keep models resident |
| Realtime transport | WebRTC; LiveKit considered | Realtime frames and barge-in, separate model streaming support |
| Queue/cache | Redis | Task state, temporary cache, cancellation, rate limits |
| Metadata | PostgreSQL | Tenants, voice assets, consent and sessions |
| Media | Private S3-compatible storage | Encrypted recordings and synthesized media with retention |
| Observability | OpenTelemetry, Prometheus, Grafana | Per-stage latency, model/worker health and errors |
| Runtime | Docker; GPU inference worker pools | Scale STT, LLM and TTS independently |

### 9.1 Model licenses and compliance gates

- IndicF5 model page currently lists **MIT**, supports the five languages, and documents reference-audio + reference-transcript conditioning: https://huggingface.co/ai4bharat/IndicF5
- AI4Bharat IndicConformer supports 22 scheduled languages; upstream project lists **MIT**: https://github.com/AI4Bharat/IndicConformerASR
- Silero VAD: verify exact upstream code and model license in chosen commit.
- WhisperX/alignment: check license of **every alignment checkpoint**, including language-specific components; default availability differs by language.
- Original F5-TTS and third-party derivatives may have **different licenses for code and weights**. Never assume an inherited permissive license.
- Audit datasets, voice-artist agreements, speaker consent, LLM weights, speaker encoders and optional model services before launch. Obtain legal review for applicable Indian privacy and consumer rules.
- Pin model commits + checksums and maintain a **model registry** recording license, provenance, allowed usage and evaluation score.

## 10. Functional Requirements (Must Have)

| ID | Requirement | Acceptance test |
|---|---|---|
| FR-01 | Register verified speaker consent before recording is activated | Unverified user cannot synthesize voice |
| FR-02 | Guided recordings with displayed language and exact script | Recording and transcript are linked |
| FR-03 | Store master audio and derived analysis copies separately | No unexpected irreversible changes |
| FR-04 | Run VAD speech segmentation | Returned intervals valid and inspected |
| FR-05 | Compute F0 and energy features | Report stored with unit/sample rate/version |
| FR-06 | Align verified transcripts where per-language model passes QA | Timestamp accuracy test or explicit unavailable status |
| FR-07 | Select one or more approved reference clips | Model uses correct clip/transcript |
| FR-08 | Create/update/deactivate/delete voice profile | API and storage state agree |
| FR-09 | Prevent using a speaker's voice in unauthorized tenant | Cross-tenant request denied |
| FR-10 | Synthesize new text using selected registered voice | Returns correct WAV/PCM metadata |
| FR-11 | Accept and preserve supported locale codes | Five-language integration tests pass |
| FR-12 | Audio transcription through replaceable STT adapters | Known utterances recognized per language |
| FR-13 | Detect end of speech without excessive early cutoff | Paused-speaker test passes |
| FR-14 | Multilingual LLM reply with conversation context | Tested conversation scenarios pass |
| FR-15 | Use approved business tools for factual requests | No fabricated order/booking answers |
| FR-16 | Normalize numbers, acronyms and named entities for speech | Language-specific golden samples pass |
| FR-17 | Choose reference style and optional pause policy | Config metadata and selected audio visible in traces |
| FR-18 | Play audio and support interruption | Barge-in cancels playback/queued tasks |
| FR-19 | Record per-stage traces and metrics | Dashboard shows end-to-end and stage latency |
| FR-20 | Rate-limit, authenticate, encrypt and audit | Security tests pass |
| FR-21 | Export or delete speaker assets and revoke consent | No further synthesis and defined deletion process verified |
| FR-22 | Return clear model-unavailable / language-unsupported errors | No misleading fallback or silent language switch |

## 11. Non-Functional Requirements

| ID | Category | Target / rule |
|---|---|---|
| NFR-01 | Naturalness | MOS ≥ 4.3/5 *goal*, per-language human panel |
| NFR-02 | Pronunciation | ≥ 98% human-reviewed target on controlled words; also track STT CER/WER |
| NFR-03 | Similarity | Calibrated embedding metrics + blinded human identity ratings |
| NFR-04 | Latency | Median first audible audio ≤ 1.2s; P95 ≤ 2.5s *stretch, not guarantee* |
| NFR-05 | Interruptibility | Confirmed barge-in stops playback within 300ms *target* |
| NFR-06 | Availability | Set SLO after pilot (e.g., 99.9% with redundancy, if feasible) |
| NFR-07 | Concurrency | First pilot: 5 stable live sessions; scale after load tests |
| NFR-08 | Security | TLS, encrypted media, scoped access, secrets management, privacy-aware logs |
| NFR-09 | Maintainability | Language/model adapters and clear versioned API contracts |
| NFR-10 | Recoverability | Idempotent enrollment tasks, safe worker retries, graceful model failures |
| NFR-11 | Privacy | Consent proof, retention, deletion SLA and incident response documented |

## 12. Latency Budget and Conversation Feel

**Time to first audio** = turn-end decision + final/stable transcript (if required) + first useful LLM phrase + first playable TTS audio + transport/playback. Some work may overlap.

| Stage | Illustrative engineering budget |
|---|---:|
| Turn-end confirmation | 250ms |
| STT final stabilization | 100ms |
| LLM first useful phrase | 250ms |
| TTS first playable chunk | 450ms |
| Transport/playback | 150ms |
| **Example total** | **1,200ms** |

These are **targets, not verified performance**. IndicF5 full-utterance generation may exceed the TTS budget. Benchmark exact GPU and model version immediately. If not viable, benchmark a compatible licensed fast/streaming TTS alternative and keep IndicF5 as quality/offline backend.

Track: VAD onset, end-of-speech, STT partial/final, LLM first token/phrase, TTS request/first audio/complete audio, playback start, real-time factor (RTF), GPU memory, cancellation delay and queue wait. Separate **turn-taking pause** from **prosodic pause inside output**.

## 13. Example APIs (proposed contracts)

All APIs versioned under `/v1`. Enforce authentication, tenant authorization and consent checks on synthesize and playback paths.

| Method | Endpoint | Purpose |
|---|---|---|
| `POST` | `/v1/voices` | Create enrollment record |
| `POST` | `/v1/voices/{voice_id}/consent` | Attach verification/permission |
| `POST` | `/v1/voices/{voice_id}/recordings` | Upload audio and exact transcript |
| `POST` | `/v1/voices/{voice_id}/analyze` | Queue analysis job |
| `POST` | `/v1/voices/{voice_id}/approve` | Activate after QA |
| `GET` | `/v1/voices/{voice_id}` | Fetch safe profile metadata |
| `DELETE` | `/v1/voices/{voice_id}` | Revoke and schedule deletion |
| `POST` | `/v1/tts/synthesize` | Generate WAV/PCM response or async job |
| `POST` | `/v1/stt/transcribe` | Transcribe audio |
| `POST` | `/v1/sessions` | Create live session with voice + languages |
| `WS` | `/v1/sessions/{session_id}/events` | Prototype audio/events; production WebRTC separately |
| `GET` | `/healthz` | Readiness and liveness |

Example synthesis request:

```json
{
  "voice_id": "v_001",
  "text": "నమస్కారం అండి, మీకు ఎలా సహాయం చేయాలి?",
  "language_code": "te-IN",
  "style": "calm",
  "format": "wav",
  "request_id": "req_001"
}
```

Response: audio bytes with proper sample rate and content type, or job ID if asynchronous. Do not promise native model parameters named `style` or `speed`: the **application adapter** implements reference selection and other supported behaviors.

## 14. Data Model (PostgreSQL + Private Object Storage)

- `tenants(id, name, policies, created_at)`
- `users(id, tenant_id, role, status)`
- `speakers(id, tenant_id, verification_status, created_at)`
- `speaker_consents(id, speaker_id, version, scope, evidence_uri, granted_at, revoked_at)`
- `voice_profiles(id, speaker_id, status, baseline_model_version, created_at, deleted_at)`
- `recordings(id, voice_id, language_code, style, audio_uri, transcript, duration_ms, sample_rate, qc_status)`
- `voice_features(recording_id, features_version, pitch_json, energy_json, vad_segments_json, alignment_json)`
- `voice_references(id, voice_id, recording_id, language_code, style, rank, approved)`
- `voice_adaptations(id, voice_id, checkpoint_uri, training_rights_ref, eval_report_uri, status)`
- `sessions(id, tenant_id, voice_id, input_language, output_language, started_at, ended_at)`
- `model_registry(id, model_name, commit_hash, license, rights_review, last_eval_at)`
- `audit_events(id, actor_id, action, target_id, request_id, timestamp)`

Do not store raw audio in PostgreSQL. Store encrypted objects, signed short-lived URLs and strict tenant ACLs. Keep original audio separate from generated content. Protect access and retention policy for backups and worker caches.

## 15. Repository Layout

```text
bharat-voice-ai/
├── apps/
│   ├── web/                       # React recording studio + live chat
│   └── api/                       # FastAPI gateway
├── services/
│   ├── enrollment/                # Consent, recording quality, profiles
│   ├── audio_analysis/            # FFmpeg, VAD, Librosa, alignment, speaker QA
│   ├── stt/                       # IndicConformer/Whisper adapters
│   ├── llm/                       # Instruct model, tools, memory, prompts
│   ├── language/                  # Language registry and normalization
│   ├── prosody/                   # Reference/style/phrasing planner
│   ├── tts/                       # IndicF5 and alternate TTS adapters
│   └── orchestrator/              # Realtime turns, audio queue, interrupts
├── packages/
│   ├── schemas/                   # Typed API contracts
│   └── telemetry/                 # Traces, timers, metrics
├── configs/
│   ├── languages.yaml             # Five locale definitions
│   └── models.yaml                # Pin models, licenses, capabilities
├── evaluations/
│   ├── golden_audio/              # Permissioned datasets; don't commit PII
│   ├── stt/                       # WER/CER per locale
│   ├── tts/                       # MOS, identity, pronunciation, prosody
│   └── latency/                   # Hardware and load test results
├── infra/                         # Docker, GPU, scaling, security
├── docs/                          # Architecture, requirements, API
└── tests/                         # Unit, integration, security, end-to-end
```

## 16. Detailed Build Phases, Deliverables and Exit Gates

**Estimated effort:** ~10–14 weeks for a serious small-team pilot, longer for production-grade high concurrency, expressive fine-tuning and five-language QA. These are planning estimates, not guaranteed deadlines. Do not proceed past a gate without evidence.

### Phase 0 — Model/rights feasibility (Week 1)

**Build:** Exact checkpoint licensing inventory; model install on target workstation/GPU; record one authorized reference; benchmark IndicF5, IndicConformer and shortlist LLMs.  
**Deliverables:** `MODEL_MATRIX.md`, license registry, baseline language/latency test table.  
**Exit:** All five languages can produce basic TTS output and STT results; model access and legal usage path are documented; realistic GPU requirement known.

### Phase 1 — Multilingual core skeleton (Week 2)

**Build:** FastAPI app, Postgres schema, S3 test storage, language registry, pluggable STT/LLM/TTS protocols, health endpoint, CI tests.  
**Deliverables:** Running service skeleton + Docker Compose.  
**Exit:** Configuration supports five locales; fake adapters pass contract tests; records are tenant-scoped.

### Phase 2 — Enrollment studio and QC (Weeks 3–4)

**Build:** Consent UI; scripted recording; waveform previews; audio validation; VAD/Librosa jobs; exact transcripts; reference ranking; per-language QA.  
**Deliverables:** Register and analyze a permitted speaker, create voice profile.  
**Exit:** A user can enroll, inspect their recordings, consent and delete them; profile usable by TTS adapter.

### Phase 3 — TTS and voice identity (Weeks 4–5)

**Build:** Preloaded IndicF5 worker; same-language synthesis; compare reference choices and languages; speaker-embedding and human test framework.  
**Deliverables:** Voice playground with ten unseen sentences per language and evaluation reports.  
**Exit:** At least one speaker/language passes defined initial identity/naturalness quality; remaining language failures are documented.

### Phase 4 — STT + multilingual LLM (Weeks 5–6)

**Build:** STT tests across five languages, partial-transcription strategy, language routing and manual correction; LLM with tools and speech-friendly response formatter.  
**Deliverables:** Speech → transcript → verified LLM text response demo.  
**Exit:** Correct language routing and acceptable STT error on representative clean speech; no invented business facts in test scenarios.

### Phase 5 — End-to-end conversation (Weeks 7–8)

**Build:** Connect STT → LLM → TTS; browser audio sessions; turn detection; per-stage trace IDs; playback and cancellation.  
**Deliverables:** Push-to-talk first, then live voice demo with saved voice.  
**Exit:** Successful scripted question/answer in each language, correct selected output voice; end-to-end timing reported.

### Phase 6 — Prosody and speed tuning (Weeks 9–10)

**Build:** Per-language normalization, style references, phrase-aware pacing, natural joins, latency experiments, fallback backend benchmarks if necessary.  
**Deliverables:** Comparative A/B audio panel; quality and latency dashboard.  
**Exit:** Demonstrable improvement in human-rated naturalness without unacceptable speaker-identity drift or latency penalty.

### Phase 7 — Security and scalable pilot (Weeks 11–12)

**Build:** Tenant ACLs; consent revocation; encryption; quotas; rate limits; queue and GPU pools; logging hygiene; concurrent session and failure testing.  
**Deliverables:** Pilot deployment runbook + operations dashboards.  
**Exit:** 5 concurrent sessions stable under defined test traffic, deletion flow verified, incident/fallback behavior tested.

### Phase 8 — Five-language quality gate and expansion (Weeks 13–14+)

**Build:** Native-speaker review panels, code-switching tests, speaker identity across languages, noisy audio, pronunciation dictionary and formal release decisions.  
**Deliverables:** Language-specific readiness scorecard and production decision.  
**Exit:** Release only languages/voices that pass. Mark others `beta` or `experimental`, not production-ready.

## 17. First 10-Day Action Plan (Implementation Order)

| Day | Work item | Concrete artifact |
|---|---|---|
| 1 | Create repo, docs, Python environment, model registry | README, config, environment scripts |
| 2 | Install/benchmark IndicF5 on authorized Telugu + Hindi reference | WAV outputs + timing logs |
| 3 | Test Tamil, Kannada, Malayalam samples | TTS five-language report |
| 4 | Benchmark IndicConformer vs faster-whisper on five-language recorded samples | STT WER/CER table |
| 5 | Select test LLM and validate multilingual instruction following | LLM transcript/evaluation sheet |
| 6 | Implement basic FastAPI adapters for STT, LLM and TTS | Working API contracts |
| 7 | Add consent-first recording/upload UI and audio conversion | Enrollment recording demo |
| 8 | Integrate VAD + Librosa + reference selection | Acoustic and quality JSON |
| 9 | Store reference profile + use it in `/synthesize` | Persisted authorized voice demo |
| 10 | Wire a push-to-talk STT → LLM → TTS path and trace timestamps | First end-to-end pilot |

Some tasks will take longer on incompatible hardware; preserve the sequence and exit criteria even if dates shift.

## 18. Testing and Acceptance Matrix

### 18.1 Test dataset design

For **each language**, collect permissioned recordings from multiple consenting native speakers, with a balanced mix of accent, gender presentation, microphone conditions and conversational styles. Include: greetings, questions, names, currency, times, numbers, long explanatory sentences, quiet speech, interruptions, multi-turn references and code-switching.

### 18.2 Key metrics

| Quality area | Metric | Required evidence |
|---|---|---|
| Speech recognition | WER/CER per locale and noise condition | Reference transcripts vs STT |
| Speech naturalness | MOS 1–5 | Blinded native-speaker ratings |
| Target speaker identity | Human similarity votes + embedding cosine calibrated against impostors | Original vs generated speech |
| TTS intelligibility | Human word-level correctness + independent ASR check | Held-out sentence packs |
| Accent and language | Native-speaker pronunciation ratings, wrong-language rate | All five locale packs |
| Prosody | Listener naturalness, pause appropriateness, pitch contour statistics | Calm/question/empathetic packs |
| Real-time | End-of-turn → first audio p50/p95; RTF; queue wait | Real devices + target GPU |
| Interruptions | Confirmed barge-in → audio stop | Noisy and clean live calls |
| Security | Unauthorized voice access, replay, deletion and audit tests | Test logs and reviews |
| Reliability | Concurrent sessions, worker restarts and backpressure | Pilot load reports |

**Cross-language separate gate:** Test one reference language → each target output language. Do not silently claim equivalence to native-language references.

## 19. Commercial, Privacy and Abuse Controls

- Obtain **explicit speaker authorization** before cloning; document permitted uses, tenant, duration and withdrawal method.
- Verify speaker ownership with interactive/liveness challenge where practical; verification is risk reduction, not absolute proof.
- Restrict access to voice profiles by organization and role; prohibit cloning callers automatically.
- Provide immutable audit events, revocation and deletion, retention policies and backup/cache cleanup.
- Clearly disclose synthetic-agent operation to end users where appropriate and prevent deceptive or fraudulent impersonation.
- Encrypt recordings and consent artifacts, sign expiring download URLs, implement least-privilege credentials and avoid retaining raw session recordings by default.
- Review applicable Indian data protection, platform, telephony and AI-related rules with qualified legal counsel before commercial launch.

## 20. Scalability and Production Deployment

- Stateless API + session orchestrator, with independent STT, LLM and TTS worker pools.
- Preload models in warmed GPU workers and cache allowed non-personal configuration, not unrestricted voice material.
- Use per-tenant quotas, admission control, cancellation, priorities and worker health reporting.
- Deploy small initially; benchmark CPU/Mac development vs actual NVIDIA GPU inference. Hardware sizing should come from measurement, not guesses.
- Scale TTS replicas based on queue length, synthesis latency, GPU utilization; scale STT/LLM separately.
- Define explicit timeout, retry policy and safe failure response; never silently change the registered voice.
- Include deployment rollback and model-version pinning; A/B releases require legal and quality checks.

## 21. Risks and Mitigations

| Risk | Why it matters | Mitigation |
|---|---|---|
| IndicF5 high generation delay | Live agent sounds slow | Benchmark first; keep replaceable low-latency TTS backend |
| Voice resembles wrong person | Product's main promise fails | Reference QA, speaker embeddings, human tests, adaptation if justified |
| Pitch/silence data mistaken for synthesis control | Incorrect technical design | Keep analysis/prosody planner separate from TTS API; validate supported controls |
| Malayalam/Tamil/Kannada pronunciation errors | Inconsistent language quality | Per-language normalization and native-speaker panels |
| Cross-language identity drift | Same speaker sounds different | Separate experimental release gate, multilingual references |
| STT mistakes with mixed English | Misunderstood requests | Model A/B tests, language hints, entity correction |
| Clipped/overcleaned audio | Distorts voice identity | Retain master, conservative cleaning and QC thresholds |
| Unsupported aligner | False word timings | Test model per locale; report unavailable if unsupported |
| Model license conflicts | Prevents commercial release | Exact checkpoint and downstream dependency audit |
| Unauthorized voice creation | Privacy, fraud, trust risk | Verified consent, abuse controls and deletion/revocation |
| Long LLM replies | Latency and awkward speech | Stream concise phrase-aware responses, measure audio continuity |

## 22. Definition of Done

### MVP (functional, not necessarily commercial release)

- [ ] Five configured language adapters load and pass basic STT/TTS smoke tests.
- [ ] One speaker gives consent and can enroll a saved voice with valid reference audio/transcript.
- [ ] Silero and Librosa analysis reports are stored and correctly labeled.
- [ ] Same-language IndicF5 synthesis generates unseen sentences recognizably in registered voice.
- [ ] Full push-to-talk STT → LLM → registered TTS flow works in all five test languages.
- [ ] Per-stage latency and basic voice quality measured; limitations documented.
- [ ] A voice can be revoked, deleted and blocked from further synthesis.

### Commercial pilot

- [ ] All license/provenance rights and consent processes signed off.
- [ ] Native-speaker and speaker-similarity results meet per-language gates.
- [ ] Response-delay and interruption SLOs tested on deployment hardware; fallback policy defined.
- [ ] No automatic cloning of conversation participants.
- [ ] TLS, tenant ACLs, secure media access, audit and retention policy tested.
- [ ] Five concurrent pilot sessions survive stress and worker recovery.
- [ ] User-facing limitations and supported languages/styles clearly displayed.

## 23. Immediate Next Step

**Do not start by training a new foundation model or building a complex dashboard.** Begin with a **benchmark harness and a consented reference recording**: measure IndicF5 speaker fidelity and generation latency in the five requested languages; evaluate the STT and LLM independently; only then commit to the realtime orchestrator and infrastructure budget.

### Primary technical references (review exact revisions before deployment)

- IndicF5 model page: https://huggingface.co/ai4bharat/IndicF5
- IndicF5 project source: https://github.com/AI4Bharat/IndicF5
- IndicConformer ASR: https://github.com/AI4Bharat/IndicConformerASR
- IndicConformer multilingual model: https://huggingface.co/ai4bharat/indic-conformer-600m-multilingual
- Silero VAD: https://github.com/snakers4/silero-vad
- Librosa: https://librosa.org/doc/latest/index.html
- WhisperX alignment: https://github.com/m-bain/whisperX
- FastAPI: https://fastapi.tiangolo.com/
- LiveKit: https://docs.livekit.io/

---

**Architecture decision:** One reusable speaker identity profile; multiple language-specific reference/style selections; a replaceable multilingual STT–LLM–TTS stack; independent measurement of voice naturalness and conversational latency. This avoids locking commercial scalability to an unverified model capability.
