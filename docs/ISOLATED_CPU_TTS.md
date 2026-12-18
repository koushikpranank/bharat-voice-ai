# Isolated CPU call voice

Current update: [clause streaming, measured STT profiles, cache telemetry and optional extra-core replicas](STREAMING_CALL_OPTIMIZATION.md) extend this initial implementation. The measurements below retain the initial baseline.

Implemented locally on 23 November 2026. Render deployment is deferred at the user's request. The current voice stays on the pinned Hima INT8 checkpoint with Srinivas, seed 1729, original spectral balance, the existing normalization/pronunciation rules and subtle delivery profiles. Existing Piper voices and Playground tuning remain available.

## Run locally

From the project root, install the small dedicated worker environment once:

```sh
uv --cache-dir .local/uv-cache venv .local/tts-venv --python .venv/bin/python
uv --cache-dir .local/uv-cache pip install --python .local/tts-venv/bin/python -r services/realtime_tts/requirements.lock
.venv/bin/python -m scripts.run_local --with-ollama --without-clone
```

On Windows, replace the virtual environment `bin/python` paths with `Scripts/python.exe`. Existing main-environment/STT dependencies and the configured local checkpoints are still required. Model assets can be provisioned with `python -m scripts.download_frozen_voice`; checksums come from `configs/bilingual-voice-lock.json`.

The launcher starts independent processes:

| Component | Local address | Responsibility |
| --- | --- | --- |
| Studio | `http://127.0.0.1:5173` | Playground controls and browser playback |
| API/gateway | `http://127.0.0.1:8000` | Authentication, orchestration and compatibility endpoints |
| CPU TTS | `http://127.0.0.1:8002` | One warm model and one inference lane |
| CPU STT | `http://127.0.0.1:8003` | Warm configured Whisper checkpoint, its own inference lock |
| Ollama | `http://127.0.0.1:11434` | Reply LLM, separate process as before |

Cloning remains in its optional separate worker. Training/research is outside the TTS process. Separating processes isolates model memory and queues; they still share the physical machine's CPU. Total system memory includes every active component. The TTS footprint reported below covers its process alone.

The launcher generates ephemeral server-only worker keys and waits for worker health before starting the API. Keys are never sent to browser JavaScript. Stop the launcher to stop only its own children. `--in-process-models` preserves the old path for comparison. Port conflicts are reported instead of stopping unrelated processes.

In the assistant choose **Srinivas** for progressive speech. It is selected first when available. **Stop reply** and starting a new recording stop scheduled playback and invalidate the previous turn. The existing Playground endpoint still returns a complete WAV for downloads and slider tuning; progressive delivery is the assistant's separate path.

## Voice identity and references

`configs/bilingual-voice-lock.json` records the checkpoint revision, checksums of every required asset, speaker, seed, pause setting, delivery values, pronunciation-source checksum and five reference WAV hashes. Startup refuses altered assets/settings. The baseline recordings are private local files in `.local/voice-reference/`; generated audio is ignored by Git.

To create references on a fresh machine, run `python -m scripts.freeze_call_voice --lock .local/reference-profile.json`. The checked-in lock is deliberately not overwritten. Run `python -m scripts.compare_frozen_voice` to compare the optimized runtime with those saved recordings. Comparisons measure exact sample lengths and waveform error, rather than claiming subjective listening approval.

The five full-utterance comparisons retained identical sample lengths and had at most one PCM16 least-significant-bit difference (`3.0517578125e-5` in normalized amplitude). This supports the runtime/thread change retaining the voice. Splitting a long paragraph restarts phrase generation and can change rhythm/prosody; native listening review remains necessary. The original and optimized reference WAVs are available locally for that review.

## Progressive transport and scheduling

The authenticated gateway routes are:

- `POST /v1/tts/realtime/stream`: `{call_id, turn_id, text, delivery}`; returns NDJSON.
- `POST /v1/tts/realtime/interrupt`: `{call_id, turn_id}`; cancels that turn and older turns.

`call_id` is a stable safe identifier for a conversation. `turn_id` is an increasing positive integer, bounded to JavaScript's safe integer range. The gateway derives the worker namespace from the authenticated tenant and actor. A client cannot choose another tenant's namespace. Direct worker endpoints `/stream` and `/interrupt` additionally require the private `REALTIME_TTS_KEY` and a trusted `tenant_id`.

Each stream emits `start`, then ordered `audio` events, followed by `done`. An audio event includes `sequence`, `turn_id`, original phrase text, delivery, 24 kHz mono PCM16 WAV in `audio_base64`, audio duration, queue/render timings and a cache indicator. A bounded base64 envelope simplifies local playback at the cost of roughly one-third transport overhead. A telephony gateway can decode it and convert once into the provider's required codec. HTTP 200 establishes the stream; **a terminal `error` event means the turn failed**, including queue overload. Clients must check for `done`, discard old-turn audio and handle errors explicitly.

Phrases split only between complete whitespace-delimited words, with a 60-character soft limit and 100-character hard limit. The scripts stay unchanged; English remains English. Oversized unbroken words are rejected. Normalized text also has a token/character budget to bound the model prefix. A 100-step generation guard rejects runaway phrases before the codec allocates a large output; rejected phrases emit `phrase_budget` rather than clipped successful audio. Natural quiet boundaries are added where needed without overlapping spoken words. Subtle expression changes ease in over 240 ms. Generated audio is paced to roughly two seconds ahead of playback, plus the next complete phrase.

One active inference job runs per worker. Pending calls rotate in enqueue order with at most one pending phrase per call. Defaults are 32 pending jobs, a 500 ms queue deadline, 64 active calls and a bounded number of retained turn tombstones. Call-state retention expires after inactivity. These are protective bounds, not a claim that 64 calls can be synthesized promptly.

A newer turn cancels its predecessor. Cancellation is checked before and after every ONNX graph invocation; a graph already executing runs to its next check. Queued work is removed, invalid audio is discarded, and the browser stops both playing and scheduled sources. Disconnects also cancel generation. Model weights and speech speed remain unchanged.

## Emotion and cache behavior

The isolated spoken-reply route asks the existing reply LLM for `{reply, delivery}` in one response. The gateway reuses the validated hint. Unknown delivery names fall back to calm. The separate sentiment LLM call is skipped for this path. The standalone Playground retains its explicit text-emotion analysis and tuning workflow.

`configs/tts-approved-cache.json` contains the one approved generic greeting. Startup synthesizes it using the frozen profile. The in-memory cache is limited to 16 approved entries and 8 MiB. Arbitrary user text and personalized replies are not retained in a shared cache. Cache entries are scoped to the loaded frozen model/profile, exact phrase and delivery; a previous expression change bypasses the cache so smoothing still applies.

The reply LLM still completes its structured reply before this assistant starts TTS. This build streams generated TTS phrases; streaming LLM clauses is a further latency improvement. An STT/LLM/network budget must be measured before claiming a subsecond complete conversation turn.

## Local comparison

Apple M4 Pro, 12 logical CPUs, 24 GB RAM. All timings below concern TTS unless explicitly stated. The HTTP paragraph stream is paced near playback speed, so full stream duration is intentionally longer than offline generation time.

| Measure | Original path | Isolated path |
| --- | --- | --- |
| First paragraph audio available | About 4.60 s, complete WAV | 0.366 s, first completed phrase |
| Paragraph memory | 3,153 MiB peak, four-thread offline test | 1,141 MiB HTTP peak; 1,235 MiB isolated offline replay |
| Offline paragraph CPU work | 26.92 CPU-s for 63.48 s audio | 7.76 CPU-s for 63.60 s audio |
| Warm single short HTTP reply | 0.253 s | 0.34–0.36 s with one inference thread |
| Twenty uncached replies arriving together | p95 4.09 s, all complete | 2 complete, 18 queue-deadline rejections at the 500 ms queue cap |
| Twenty exact cached greetings arriving together | No approved cache | All complete; p95 0.040 s in the isolated burst test |
| Active inference interruption | No cooperative inference cancellation | Ten tests: compute released in 0.037–0.041 s; no audio emitted for those interrupted jobs |
| Full-utterance reference identity | Original profile | Five equal sample lengths, at most one PCM16 sample-level difference |

The offline paragraph CPU reduction is about 71%, with additional phrase-generation overhead compared with simply changing the original runtime's thread count. The lower single-reply speed is a deliberate CPU/memory tradeoff. Successful-request latency must always be read alongside rejected-request counts.

The first ten-minute staggered twenty-caller trial completed 1,655 replies at first-audio p95 0.358 s, with 12 early HTTP 429s caused by counting finished test calls against the active-call limit. That bookkeeping issue was corrected and regression-tested; a separate final trial records the revised behavior. This initial run peaked at 702 MiB and used 564.65 CPU-s over 607.18 wall seconds, about 0.93 occupied CPU core on average. A one-vCPU deployment would have very little compute headroom at that duty cycle.

The final ten-minute twenty-caller trial completed **1,664 replies and expired 3** at the queue deadline. First-audio p50 was 0.361 s and p95 was 0.673 s, with a 0.924 s maximum among responses that produced audio. Sampled peak RSS was 1,035 MiB. It used 594.77 CPU-s over 607.16 wall seconds, **0.98 occupied core on average**. This trial ran with the separate studio/STT/LLM processes present, including some development integration activity; it remains a local stress test rather than a controlled Render capacity result. These data leave insufficient one-core headroom for a production twenty-call claim.

A compact, non-secret machine-readable report is saved in `evaluations/cpu-tts-serving-local.json`. The long soak began after the call-tracking fix and before the additional runaway-phrase guard was loaded into its process. That guard passed separate real-reference and runaway-input checks. The final normally launched service then passed an authenticated browser-facing stream check, with unchanged reference sample length and at most one PCM16 sample-level difference.

A final post-update **ten-caller** check completed **all 84 replies** over 67.06 seconds, with **zero rejections**, first-audio p95 **0.344 s**, sampled peak RSS **660 MiB**, and **28.93 CPU-s** (about **0.43 occupied core** on average). This is a conservative local TTS planning point, not a certified ten-call complete voice-agent capacity. The actual STT, reply-LLM, telephone transport, multi-hour reliability and Linux host still need their own release tests.

The real local reply-LLM integration took 4.07 s for one short response, without a separate sentiment call. Thus a complete STT + LLM + speech turn has not met the one-second target. Process separation gives independent resource controls; upstream model speed remains a separate limit.

## Repeatable validation

```sh
.venv/bin/pytest -q
.venv/bin/ruff check apps/api services packages tests scripts research infra/migrations
cd apps/web
npm run build
npm test
npm run format:check
```

Worker timing and soak commands use the private key in an environment variable; do not put it in command-line arguments or published output:

```sh
.venv/bin/python -m scripts.benchmark_call_tts --url http://127.0.0.1:8002
.venv/bin/python -m scripts.benchmark_call_tts --soak-seconds 600 --calls 20 --output .local/tts-pilot/soak.json
# Later release gate: at least two hours on the actual deployment host.
.venv/bin/python -m scripts.benchmark_call_tts --soak-seconds 7200 --calls 20 --output .local/tts-pilot/soak-2h.json
```

The launcher intentionally keeps keys inside child environments. For independent benchmark sessions, start the worker with a server-only key you control, or use a trusted local process to read the launched API's configured worker settings. Keep any local credential file private and ignored.

The included soak generates real model audio for a repeated bilingual phrase, staggered across callers every 7.2 seconds. It approximates a 40% bot-speaking duty cycle for that phrase. It does not simulate STT, the reply LLM, telephony, varied business scripts or a real human listening test. Run those additional scenarios before admitting production calls. Report completion/rejection counts alongside latency percentiles; rejected turns must never disappear from capacity results.

## Render preparation and remaining gates

`infra/Dockerfile.realtime-tts` packages only the CPU TTS dependencies and verified model assets. No STT checkpoint, Ollama model, clone model, database or browser bundle is installed. `render.tts.yaml` describes a single warm authenticated pilot service, health check and queue bounds. It has not been deployed. Docker is installed locally but its daemon was unavailable, so the image still needs an actual Linux build/smoke test. See [Render Blueprint fields](https://render.com/docs/blueprint-spec).

Use a private service when the gateway is in the same Render private network; use an authenticated web service when the gateway is elsewhere. Keep one instance until the gateway can route a call's streams/cancellation to the correct worker or provide shared cancellation state. Bake the model into an immutable image rather than attaching a model disk that prevents horizontal scaling. Workspace and replica charges need their own budget. See [Render scaling](https://render.com/docs/scaling).

Before commercial release, resolve the upstream model's `other` license into clear hosting terms. The original [production plan](CALL_AGENT_PRODUCTION_PLAN.md) defines full-call latency, queue, interruption, memory-soak and pronunciation acceptance gates.

Further scaling priorities: measure a realistic cache hit rate; shorten replies naturally; route stable LLM clauses as they arrive; profile ONNX prefill/codec costs; and benchmark additional one-thread model workers on separate CPU cores. More replicas duplicate model memory. A larger batching/export change requires reference-audio regression review. The current local work does not establish twenty uncached simultaneous replies on a one-CPU budget.

## STT integration finding

A real bilingual reference clip exposed poor text from the existing short encoder-window shortcut. The isolated STT worker therefore defaults to a full 30-second encoder context (`STT_MIN_ENCODER_SECONDS=30`), while quick mode can still use beam size one. A local probe took about 3.17 seconds with full-context/beam-one recognition, versus 5.33 seconds for the full-context/beam-five API test. The previous cropped-window API test took 1.82 seconds but returned garbled text. These small tests do not certify transcription accuracy; English words were transcribed phonetically in Telugu and some Telugu words were still wrong. The old in-process comparison path retains its existing setting. STT needs independent accuracy/latency work before a real call-agent release.

Validation for this implementation: **158 Python tests passed, one optional test skipped; 35 browser tests passed; Python lint, web production build, frontend formatting and diff whitespace checks passed.** The local ten-minute runs and final one-minute check are smoke/stress evidence; the proposed multi-hour Render release soak is still pending.
