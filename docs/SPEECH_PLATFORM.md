# Speech platform: profiles, API and reviewed learning

Implemented and verified locally on 18 December 2026. Studio: `http://127.0.0.1:5173/`. API: `http://127.0.0.1:8200`. The separate Voiceagent application on port 8000 is unchanged.

## Preserved voice and catalogue

**Promotional Female — Natural Flow** remains saved with its same private speaker, pinned model, pronunciation source, seed 2026, original pitch and timing, light EQ, and emotions off. The complete promotional script generated through the new API is byte-identical to the approved 53.83-second WAV, SHA-256 `a3f4777addc93730eb7db8ceb9681e6247f791718b62832c37202b0619ac5085`. Its immutable sample serves those same bytes.

Eleven profiles are installed: Venkatesh and Padmavathi Piper voices; Srinivas, Bhavana and Promotion Reference Hima voices; and six saved female promotional/neutral presets. Hima preview voices share the existing CPU model. Unavailable assets are reported explicitly, without switching the speaker. Profiles currently use `te-IN` with existing Telugu/English code switching. This release does not add Hindi synthesis or certify every mixed-language pronunciation.

All eleven have playable cached samples. Saved recordings are reused. Other samples are prepared by a background worker and served without inference on GET. Custom creation/update queues a version-specific sample job. Until preparation finishes, the UI displays its status. A profile changing during sample generation requeues the latest version.

## 8 kHz female call voices

Bhavana (`bhavana`, v3) now opens at 1.05× and Promotion Reference (`promotion_reference`, v2) retains its 1.00× pace. Both use **Sweet and clear · Calls**. The local workspace defaults to Bhavana and pins Promotion Reference directly below it. Bhavana v2 remains accessible at its original pace through the versioned profile and sample URLs. Both default to 8 kHz mono PCM16 in WAV, including their cached Studio samples. Use `overrides.audio.output_format = "pcm_s16le"` for raw telephony audio or explicitly set `overrides.audio.sample_rate = 24000` for a studio export. Existing consumers that require 24 kHz should request that rate. The original profile settings and cached samples remain accessible through the respective profile and sample URLs with `?version=1`.

| Voice | Volume | Warmth | Emphasis | Brightness |
| --- | --- | --- | --- | --- |
| Bhavana | +1.25 dB | +1.25 dB | +2.75 dB | +3.5 dB |
| Promotion Reference | +2.5 dB | +1.5 dB | +1.5 dB | +1.25 dB |

The `sweet_call` tone filters rumble below 90 Hz and shapes the voice around 460, 1850 and 2950 Hz before conversion. This keeps brightness within phone bandwidth. A soft peak limit bounds loud syllables. Pitch shift, compression, emotions and fillers stay off. The saved Natural Flow promotional profile retains its original 24 kHz settings.

Local mixed Telugu and English test clips lasted 8.64 seconds for Bhavana and 7.29 seconds for Promotion Reference, matching their respective earlier versions. Neither clip clipped. G.711 µ-law and A-law round trips preserved sample counts and produced 37.15–37.53 dB quantization signal-to-noise ratios. These are local codec simulations. Carrier processing and subjective voice quality still need listening checks on a real call.

## Strict schema and controls

The authoritative Pydantic contract is `services/speech_platform/schema.py`; unknown fields and non-finite numbers are rejected.

| Category | Fields and units |
| --- | --- |
| Identity | `id`, `name`, `display_name`, `is_custom`, `locale`, `engine`, `model_version`, `use_case`, `sample_audio_url`, `version` |
| Provenance/status | `source_voice`, `source_preset_id`, `speaker_sha256`, `seed`, `emotions`, `available`, `is_default`, `sample_ready` |
| `prosody` | `pitch`: −4 to +4 semitones; `pace`: 0.8–1.5 multiplier; `volume`: −12 to +6 dB |
| `pacing` | `pause_ms`, `sentence_gap_ms`: native (`null`) or 60–500 ms; `breath_fillers`: 0/off, 1/subtle, 2/occasional |
| `style` | `tone` supports `original`, `deep_clear` and `sweet_call`. Warmth, emphasis and brightness accept −6 to +6 dB. Compression accepts 0–100. |
| `audio` | `sample_rate`: 8000/16000/24000; `output_format`: `wav`/`pcm_s16le`; always mono, 16-bit |
| Language | `pronunciation_rules`: `{word, say_as}` array; `vocabulary_overrides`: word-to-spelling map; at most 24 combined rules |

Profile synthesis requires emotions off. The approved Natural Flow preset retains native pitch, pace 1, −1.5 dB volume, +0.5 dB warmth, +0.75 dB emphasis/brightness, compression/fillers off. Pause controls govern external phrase gaps, not internal phoneme timing; paragraph breathing room is retained.

English stays in English. Telugu Latin hints such as `నమస్కారం = na-mas-KAA-ram` resolve through the existing source-guided adapter into Telugu spelling before synthesis. Ambiguous hints fail validation. Uppercase hint letters do not provide an independent stress engine.

Stock and approved saved profiles are immutable. Duplicate them to edit a custom voice. Custom writes require `expected_version`; stale updates return `409`. Complete settings and actor provenance are retained in snapshots. Deletion archives a non-default custom profile, preserving history. Tenant-specific SQL preferences persist the default, initially falling back to the existing saved default pointer.

## Studio

The two pinned **Play call** buttons serve the saved 19-sentence phone demos from encrypted tenant storage. The audio is bound to the profile settings and checked against its SHA-256 digest. The 60.372-second Bhavana recording uses the new tempo. The 53.54-second Promotion Reference recording is the exact original decoded μ-law WAV. Back up the database, media and encryption key together. Clients can identify these samples by `call_demo_seconds`.

Studio enables `phone_preview: true` for Sweet and clear 8 kHz WAV previews. This simulates a G.711 μ-law round trip and returns a playable PCM16 WAV. External synthesis defaults to unencoded audio so telephony providers can apply their own codec. The saved call recordings remain separate from the short preview cache.

Voice Studio opens with profile cards showing name, locale, use case, saved/custom/default state and **Play Sample**. Use-case filtering supports promotional, call agent, narration and general.

Five collapsed groups contain **Prosody & Pitch**, **Pacing & Pauses**, **Fillers & Naturalness**, **Pronunciation & Vocabulary**, and **Output Format**. Actions: **Preview Text**, **Save Profile**, **Save as New Profile**, **Reset to Default**, and workspace default. Save-as prompts for a custom name. The listening player handles WAV and wraps raw PCM for browser playback. Enrollment/experimental settings are under Advanced.

Call-learning review accepts recordings/transcripts, shows evidence/metrics, and provides explicit approval, rejection and rollback. It never silently changes the selected/default voice.

## External API

All endpoints use existing authenticated tenant scope. Profile writes require admin/operator; learning promotion requires admin/reviewer. Sample URLs need authentication and are not public signed links. Keep keys on the calling backend.

| Method and path | Behavior |
| --- | --- |
| `GET /v1/profiles` | Stock and active custom profiles with controls/sample URLs |
| `POST /v1/profiles` | Create/duplicate from `source_profile_id` |
| `GET /v1/profiles/{id}` | Profile; optional `version` for historical custom snapshot |
| `PUT /v1/profiles/{id}` | Partial custom update with `expected_version` |
| `DELETE /v1/profiles/{id}` | Archive non-default custom profile |
| `GET /v1/profiles/{id}/sample?version=N` | Cached WAV; `404` while unavailable |
| `POST /v1/profiles/{id}/sample` | Queue sample preparation, `202` |
| `PUT /v1/profiles/{id}/default` | Persist workspace default |
| `GET /v1/profiles/{id}/versions` | Up to 100 recent snapshots |
| `GET /v1/profiles/runtime/stats` | Admin-only cache/private-worker metrics |
| `POST /v1/tts/standard` | Profile synthesis: buffered WAV/PCM or progressive NDJSON |
| `POST /v1/learning/ingest` | Persist post-call artifacts and enqueue analysis, `202` |
| `GET /v1/learning/calls/{id}` | State/metrics using ID from ingestion response |
| `GET /v1/learning/suggestions` | Queue filtered by `profile_id`, `state`, `limit` |
| `GET /v1/learning/engagement?profile_id=...` | Observed pace/gap/filler cohorts |
| `POST /v1/learning/apply` | Approve/reject/rollback with version checking |

Set `BHARAT_API_URL` and `BHARAT_API_KEY` in the calling backend:

```sh
curl -fsS "$BHARAT_API_URL/v1/profiles" -H "Authorization: Bearer $BHARAT_API_KEY"
```

Create a copy with `POST /v1/profiles`; omitted controls inherit from the source:

```json
{
  "source_profile_id": "promotional-female-natural-flow-v3",
  "name": "My campaign",
  "use_case": "promotional",
  "prosody": {"volume": -1.25},
  "pronunciation_rules": [{"word": "నమస్కారం", "say_as": "na-mas-KAA-ram"}]
}
```

Update the returned ID using `PUT`:

```json
{"expected_version": 1, "style": {"brightness": 1.0}}
```

Synthesize with optional request-only overrides:

```sh
curl -fsS "$BHARAT_API_URL/v1/tts/standard" \
  -H "Authorization: Bearer $BHARAT_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"profile_id":"promotional-female-natural-flow-v3","text":"నమస్కారం! Hello, how can I help you?","overrides":{"audio":{"sample_rate":8000,"output_format":"pcm_s16le"}}}' \
  -o greeting.pcm
```

PCM is little-endian signed 16-bit mono without a WAV header: 16,000 bytes per second at 8 kHz. Headers identify profile/version/model, audio format/duration, emotions off, and `X-Cache: HIT|MISS`. Category overrides merge individual controls; pronunciation lists/vocabulary maps replace that request-level field. Legacy payloads remain supported; do not mix their flat `voice`, `preset_id`, `tuning`, `seed` or other adjustments with `profile_id`.

Add `"stream": true` for `application/x-ndjson`: `start`, base64 `audio`, `done`, or terminal `error` events. Audio events identify format/rate. Each WAV packet is independently valid: decode before joining samples. Raw PCM packets concatenate directly. Close the stream on interruption; cleanup cancels the worker turn. Busy errors occurring after HTTP headers are represented by a stream error event, so clients must inspect events too.

Uncached streaming requires Hima, zero pitch shift and compression off. Only the Sweet and clear tone supports streaming with a pace multiplier. Its tempo is applied once during output conversion. Unsupported combinations return `422`; buffered synthesis supports all controls. Cached audio streams in bounded packets. Streamed misses are not accumulated into an unbounded response cache; buffered repeated phrases populate the cache.

## Isolation, warmup and bounded admission

Hima and Piper run in private workers with one CPU inference thread each. Piper defaults to one resident model; switching voices may reload it. `PIPER_MAX_RESIDENT_VOICES=2` keeps both installed Piper models when RAM allows. Hima warms the approved greeting with the exact saved seed. Piper warms installed voices sequentially before serving, retaining the last model. STT, Ollama, learning, enrollment and training remain outside these inference processes.

The profile cache is 8 MiB, 128 entries and 600-second TTL by default. Keys include tenant, prepared text, ID/version, model, seed and all effective controls. Cache hits bypass inference admission. Two active cache misses per API process are allowed by default; excess gets `429` with `Retry-After: 1`. Piper also has a one-job gate; cancellation does not release native execution capacity prematurely. Existing Hima scheduling stays bounded.

Limits/caches are per API process. More API replicas do not add inference capacity. Add inference workers on additional cores and measure before raising admission. Background sample preparation retries busy dependencies; it cannot create an unbounded inference queue. Separate sample/ASR capacity further when production measurements show contention.

## Post-call ingestion and safe evolution

Ingest JSON containing optional base64 recording, live/Whisper transcripts, duration, outcome, hangup offset in seconds, speaker segments and effective request overrides. The HTTP body cap is 20 MB; base64 reduces the practical audio size below the raw upload cap. The Studio caps files at 14 MB. Valid mono/stereo recordings are supported; long recordings must be split or supplied as transcripts. Multipart/object-reference ingestion is not implemented in this pass.

```json
{
  "call_id": "campaign-42-call-7",
  "profile_id": "promotional-female-natural-flow-v3",
  "profile_version": 1,
  "live_transcript": "Please ask Acmee about the campaign.",
  "whisper_transcript": "Please ask Acme about the campaign.",
  "call_duration": 20,
  "outcome": "callback",
  "hangup_timestamp": 20,
  "segments": [
    {"speaker": "caller", "start": 0, "end": 3, "text": "Tell me more"},
    {"speaker": "agent", "start": 4, "end": 8, "text": "Sure, here are the details"}
  ]
}
```

Recording and both transcripts are retained separately in the existing encrypted private media store. SQL stores tenant pointers, snapshots, job leases, metrics and proposals. Identical call ID/payload is idempotent; changed content for that ID returns `409`. A separate durable worker performs analysis. If recording lacks a secondary transcript, it invokes local Faster Whisper. It never overwrites the live transcript or updates external booking/opt-out outcomes.

Jobs use atomic claims, lease ownership checks, 180-second leases and retry/backoff. Expired jobs are reclaimable after restart; exhausted retries remain failed/inspectable. Admission caps outstanding jobs at 256 per tenant. Production artifact retention/expiry must be configured operationally before collecting recordings at scale.

Transcript differences produce **unverified** vocabulary/name/mixed-language candidates; ASR disagreement cannot establish correct pronunciation. Numeric/date disagreements produce verification entries with no executable patch, avoiding automatic changes to facts/prices. Reviewers should compare the audio and preview candidate spellings. No automatic speaker/model-weight training is enabled.

Timing uses supplied speaker segments: average caller utterance duration, response gap, caller overlaps/interruption rate, and agent filler counts. Missing timings are `null`; plain transcripts do not provide diarization. Engagement groups pace/gap/fillers. A proposal needs at least five calls in each of two comparable arms, a higher positive-outcome rate, no higher opt-out rate, and at least 15% longer duration. These are descriptive associations, not causal filler-effectiveness evidence.

Approve a queued suggestion:

```json
{"suggestion_id": "returned-suggestion-id", "action": "approve", "expected_version": 1}
```

Approval creates a new custom version; stock/approved profiles produce a custom fork, preserving the original and default. Stale source versions return `409`. Rejection changes only proposal state. Rollback with the current expected version restores the full prior settings/vocabulary in another monotonic version; only the latest approved version can be rolled back. Approval to v2 followed by rollback creates v3. All evidence remains retained.

## Setup and rollout

Back up SQL and private media before migration. A pre-migration database backup was saved privately under `.local/speech-platform/`. Additive migration `0003_speech_platform`, after `0002`, adds one tenant-scoped records table.

```sh
.venv/bin/alembic upgrade head
.venv/bin/python -m scripts.run_local --with-ollama --without-clone --api-port 8200
```

Launcher processes: API/web, Hima 8002, STT 8003, Piper 8007, and a separate learning/sample worker. It supplies private worker keys, reuses an existing Ollama if available, and shuts down only its children. A separately managed background process can use:

```sh
.venv/bin/python -m services.speech_platform.worker --api-url http://127.0.0.1:8200
```

| Configuration | Purpose |
| --- | --- |
| `DATABASE_URL` | Persistent shared SQL; run migrations first |
| Existing API key/tenant configuration | Background worker needs admin/operator credentials for processed tenants |
| Existing media encryption/storage settings | Durable private local volume or S3-compatible media and stable encryption key |
| Existing model paths/speaker files | Provision pinned CPU graphs and private authorized reference assets |
| `REALTIME_TTS_URL`, `REALTIME_TTS_KEY` | Existing private Hima configuration |
| `PIPER_SERVICE_URL`, `PIPER_SERVICE_KEY` | Private Piper configuration; supplied by local launcher |
| `PIPER_MAX_RESIDENT_VOICES` | Default 1; optional 2 |
| `PROFILE_CACHE_BYTES` | Default 8388608 per API process |
| `PROFILE_CACHE_TTL` | Default 600 seconds |
| `PROFILE_MAX_INFLIGHT` | Default 2 per API process |
| `PREPARE_PROFILE_SAMPLES` | Default true; enqueue missing stock samples on startup |

Run the existing bootstrap command for real API/media keys; example settings are not production secrets. `STUDIO_API_KEY`, if needed to choose among multiple local admin keys, is server-only and must never use a `VITE_` prefix. The launcher supplies ephemeral private inference credentials. Expose the authenticated API to Voiceagent and keep workers private. Production validation additionally requires PostgreSQL, Redis and private S3 storage. Replicas need shared SQL/media. Persist models, media and encryption keys across restarts. Never put private worker keys in browser settings. No Voiceagent live Gemini/OpenAI route or Render deployment was changed. Production capacity, retention and the proposed hosting budget still need validation on the target instance.

## Measured local results

Warm local CPU measurements on 18 December 2026; private reports: `.local/speech-platform/benchmark.json` and `workflow-verification.json`.

| Check | Result |
| --- | --- |
| Short buffered uncached reply | 239.32 ms wall, 2.08 seconds audio |
| Five buffered cache hits | Median 1.79 ms; p95 2.82 ms; identical bytes |
| Three uncached stream TTFA runs | 329.87 / 231.52 / 236.92 ms; median 236.92 ms, observed p95 320.57 ms |
| Telephony | 8 kHz, signed 16-bit mono; 33,280 bytes for 2.08 seconds |
| Four simultaneous misses | Two served in 515/983 ms; two `429` responses in about 28 ms |
| Twenty simultaneous cache hits | 20 completed; median 28.40 ms, p95 34.29 ms |
| Hima RSS before/after short test | 521.8 / 763.5 MiB |
| Piper RSS before/after, one model | 119.3 / 125.4 MiB |
| Worker CPU consumed during test | Hima about 2.15 CPU-seconds; Piper about 0.03 CPU-seconds |
| Full approved-script API render | Exact 53.83-second WAV, 49.02 seconds buffered wall through existing reading/backpressure path |

Three stream runs are a spot check, not a production percentile. CPU-seconds are process time, not utilization percentage. Worker RSS excludes API/STT/LLM/web/background RAM. This is not a 20 MB runtime. Use progressive short clauses for live first audio; buffered full scripts wait for complete synthesis. Twenty cached greetings do not establish twenty uncached live calls, Render capacity, a $25 budget fit, hours of memory stability, or one-second end-to-end STT/LLM/TTS.

Real checks exercised ingestion through the separate worker, proposal approval to v2, rollback to v3, profile archive and an unchanged default. Browser checks covered cached playback, custom create/edit/archive, synthesis preview and default persistence after reload. Tests cover tenant isolation, strict controls, conflicts, sample races/fingerprints, cache/PCM/streaming, private-worker authentication/admission, numeric guards and rollback. Native listening remains the acceptance check for unfamiliar words and changed delivery controls.

## Files and verification

Added `services/speech_platform/{__init__,schema,store,synthesis,learning,worker,bootstrap}.py`, `apps/api/{profiles,learning}.py`, `services/piper_worker/{__init__,main}.py`, `services/standard_voice/remote_piper.py`, migration `infra/migrations/versions/0003_speech_platform.py`, and `tests/test_speech_platform.py`.

Updated `apps/api/{db,main,contracts,settings,synthesis}.py`, `services/realtime_tts/{main,contracts,client}.py`, `services/standard_voice/library.py`, `scripts/run_local.py`, `pyproject.toml` and `.env.example`.

Added `apps/web/src/{ProfileStudio.tsx,profiles.css,profileAudio.ts}` and `apps/web/tests/profile-audio.test.mjs`; updated `apps/web/src/{App.tsx,api.ts}` and `apps/web/package.json`. README, changelog and reference-voice documentation link this workflow.

Verification: **277 Python tests passed, 1 optional test skipped; 39 frontend tests passed**. Ruff, Prettier and the TypeScript/Vite production build passed. The modified code/config files were checked for comments. Protected saved manifests, speaker tensors and pronunciation source retained their hashes. Non-fatal dependency deprecation notices remain in the test/build tools.

## Local resource check on 19 December 2026

The local launcher ran nine processes on a 12-core Mac with 24 GiB of memory. The table sums resident memory across those processes at the end of each measurement. CPU is averaged across the request, with 100% equal to one logical core. Each voice spoke the same three mixed-language sentences through the uncached 8 kHz G.711 preview path.

| Run | Hima RSS | Stack RSS | Stack CPU | First audio |
| --- | ---: | ---: | ---: | ---: |
| Five seconds idle before synthesis | 322 MiB | 972 MiB | 1.1% | — |
| Bhavana 1.05× | 756 MiB | 1,419 MiB | 26.1% | 518 ms |
| Promotion Reference 1.00× | 844 MiB | 1,513 MiB | 31.5% | 374 ms |

The stack includes the web development server, API, Hima, Piper, Whisper, Ollama, learning worker, launcher and esbuild. Whisper and Ollama were idle. These single requests exclude active recognition and reply generation. Summed RSS can count shared pages more than once, and the CPU figures exclude short-lived audio conversion subprocesses.

Git contains the code and profile definitions. The local default selection, private speaker tensors, recordings and encrypted media stay on the original machine. Restoring the same dashboard elsewhere requires the private database, media, model assets and matching keys.
