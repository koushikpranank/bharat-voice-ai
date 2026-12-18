# Clause streaming, STT profiles, cache measurement and optional TTS replicas

This extends the [isolated CPU TTS implementation](ISOLATED_CPU_TTS.md). The frozen Hima/Srinivas assets, speaker, seed, pronunciation rules and subtle emotion DSP remain unchanged. Local implementation and benchmark evidence do not establish a production call-agent capacity or one-second end-to-end speech latency.

## Streaming assistant

`POST /v1/assistant/stream` takes `{call_id, turn_id, text, language_code: "te-IN", mood}` and returns NDJSON. It emits `start`, decoded complete `text` clauses, ordered WAV `audio` events, and `done` with stage timings and the complete reply. A terminal `error` event is a failed turn, even when HTTP status is 200. Clients must wait for `done` and handle partial delivery.

The Ollama request streams a JSON object containing a delivery hint and a clause array. The parser emits a clause only after its JSON string closes, including correct escaped/Unicode decoding. Partial words, JSON syntax and instructions never enter TTS. The LLM-to-TTS queue holds at most two clauses; the output queue also holds two events. Audio lookahead remains bounded across clauses. Unknown emotion names fall back to calm, manual delivery wins over the LLM hint, and `off` uses the original calm audio path.

The fast path performs the existing tenant-scoped approved-knowledge search directly, then supplies its results as data to the reply model. It makes one reply-model request with no separate sentiment-model pass and offers no external action tools. This preserves a read-only assistant boundary; transaction fulfillment and business integration still require separate implementation. The short spoken prompt uses language guidance and a few natural examples, a 2,048-token context and four CPU LLM threads. English remains in English letters. Reply correctness and naturalness need native listener review.

Actor-scoped increasing turn numbers invalidate older streams. `/v1/tts/realtime/interrupt` stops both standalone TTS and the corresponding assistant turn. Cancelling or disconnecting closes the upstream LLM HTTP stream, cancels queued gateway work and interrupts the TTS worker. Internal clause turn-number ranges preserve monotonic cancellation without confusing later clauses or newer turns. This closes the request promptly; model-server compute cancellation latency needs its own measurement.

Official protocol references: [Ollama streaming](https://docs.ollama.com/capabilities/streaming) and [structured outputs](https://docs.ollama.com/capabilities/structured-outputs).

## STT profiles

The isolated STT worker retains the existing multilingual `whisper-large-v3-turbo` CPU INT8 checkpoint. Short-turn profiles keep the full encoder context; the earlier aggressive encoder crop is not restored.

- `STT_DECODE_PROFILE=balanced` is the isolated-worker default: beam one, a 256-token short-turn text budget and no unused timestamp decoding.
- `accuracy` uses beam three with the same text budget. It is an experimental accuracy/latency tradeoff.
- `legacy` retains the previous 96-token quick-turn budget for comparisons.

The larger text budget avoids cutting Telugu byte/subword sequences as early. Raw recognition is still returned without an LLM rewrite, translation, transliteration or spelling substitution. `STT_MIN_ENCODER_SECONDS=30` is the default; these values can be placed in `.env`. Longer turns retain their existing decoding path. A health response identifies the active profile.

`python -m scripts.benchmark_stt_profiles` compares warm CPU timing, CPU work, character/word errors and retention of Latin English words on the five local reference WAVs. This is synthetic regression evidence, not a human/telephone test set. A pinned multilingual Whisper-small candidate was also tested; its speed cannot justify adoption when its transcript errors are substantially worse. No STT checkpoint substitution is automatic.

## Cache measurement

The approved cache contains four generic prompts. It warms calm and warm variants, stays within 8 MiB and never learns arbitrary personalized replies. Exact text, loaded voice and delivery remain part of the key. A transition that would change actual emotion DSP bypasses the cache. Under the frozen Hima profile, calm/warm have no emotion DSP, so switching between those equivalent expressions can reuse the correct cached result.

Worker counters report lookups and hits by delivery, misses, transition bypasses, cached audio milliseconds and bytes served. Subtract snapshots around a workload to measure its hit rate. Include rejected requests and failed streams in latency/capacity reporting.

`evaluations/call-cache-workload.json` defines twenty illustrative turns across five conversations: generic repeated prompts, warm/calm/empathetic delivery, near misses and variable names/identifiers/amounts. This tests cache correctness and measures this specific traffic mix. **Its hit rate is not a prediction of real production traffic.** Actual traffic observation is still required.

## Optional extra-core TTS pool

The default remains one warm one-thread model process:

```sh
.venv/bin/python -m scripts.run_local --with-ollama --without-clone
```

For a machine with additional CPU and RAM, opt into two replicas:

```sh
.venv/bin/python -m scripts.run_local --with-ollama --without-clone --tts-workers 2
```

Up to four local replicas are supported. Ports are 8002, 8004, 8005 and 8006; STT remains on 8003. Every replica verifies the same frozen voice assets. Each owns an inference lane, bounded scheduler and small generic cache. The gateway uses a stable call hash to route all clauses of a call to one replica; interruptions are attempted on every configured worker, including when one is unavailable. The pool does not share mutable model/cancellation state across threads.

For separately managed workers, set `REALTIME_TTS_URL` plus `REALTIME_TTS_URLS` as a JSON array and the private server key. Pool membership is static for the gateway's lifetime. Drain active calls before changing membership or restarting the gateway; this build does not implement dynamic discovery or Render autoscaling. Additional replicas duplicate model memory. Two processes on a one-vCPU container do not provide two CPU cores and can worsen contention. The single-worker Render blueprint remains the budget-oriented default.

## Repeatable measurements

Keep worker credentials in the environment, never command arguments or browser code.

```sh
python -m scripts.benchmark_spoken_pipeline --rounds 2
python -m scripts.benchmark_clause_overlap
python -m scripts.benchmark_call_tts --urls http://127.0.0.1:8002,http://127.0.0.1:8004 --soak-seconds 60 --calls 20
python -m scripts.benchmark_call_tts --cache-workload evaluations/call-cache-workload.json
```

The overlap control uses the same spoken-model configuration, prompt and TTS pipeline in both modes; one buffers every LLM clause before releasing it, the other forwards clauses as they arrive. Each prompt is warmed before both modes so the second mode does not receive an unfair prefix-cache advantage. The full-reply API comparison also records errors; failed replies must not disappear from the result.

The pool benchmark sums process RSS and CPU-seconds across workers. Shared pages may be counted more than once in summed RSS. Staggered repeated-phrase traffic represents a specific duty cycle and differs from synchronized bursts, real callers or a combined STT/LLM/telephony load test. Render and multi-hour soak acceptance remain pending.

## Measured local results

Apple M4 Pro, CPU only. Results are stored in `evaluations/cpu-call-optimization-v2.json`.

| Test | Result |
| --- | --- |
| Same-prompt buffered vs streamed clauses, three prompts each | Median first audio **0.782 → 0.660 s**; all six replies completed |
| Greeting in that control | **0.736 → 0.289 s**, with the same approved cache available to both modes |
| Browser assistant smoke | Coherent Telugu greeting displayed; **0.62 s** to first audio ready |
| Existing STT short-turn profile | Median **2.608 s**, normalized CER **36.4%**, Latin English word recall **20%** |
| Selected balanced STT profile | Median **2.397 s**, CER **31.0%**, Latin English word recall **60%** |
| Beam-three STT profile | Median **3.483 s**, CER **28.8%**; slower, so not the default |
| Whisper-small candidate, previous quick profile | Median **0.965 s**, CER **82.6%**; rejected |
| One TTS worker, twenty staggered callers for about one minute | **167/167** complete, p95 **0.360 s**, peak **691 MiB** |
| Two TTS workers, same staggered load | **167/167** complete, p95 **0.349 s**, peak summed RSS **1,463 MiB** |
| Two-worker uncached synchronized twenty-request burst | **4 complete; 16 expire** at the 500 ms queue deadline |
| Two-worker synchronized cached greeting burst | **20/20** complete, p95 **0.037 s** |
| Illustrative five-conversation cache replay | **9/20 hits (45%)**, including six warm-style hits; all twenty turns complete |

The one- and two-worker staggered tests used about **0.88** and **0.86** occupied CPU core in aggregate respectively. The additional worker distributes work across two eligible cores and adds memory; it does not remove the total inference work. The varied cache replay pushed summed two-worker RSS to about **1,867 MiB**, leaving little room in a 2 GB service. Keep the default at one worker for the low-budget target. Extra replicas help bursts only when additional CPU capacity is available.

Both replicas returned identical PCM samples for the same bilingual phrase, and each matched the frozen reference length with at most one PCM16 sample-level difference. Phrase-boundary naturalness still needs listening review.

The STT result is an **8% median-time improvement and a 5.4 percentage-point CER reduction on five synthetic clips**. Error levels remain too high for a production accuracy claim. English preservation improved on that tiny set but is still incomplete. The small candidate's faster decoding was not accepted as a substitute for accurate mixed-language recognition.

The earlier full-reply API comparison encountered incomplete structured replies from its 64-token budget. That legacy path now allows 192 tokens for JSON replies. Because its failures would bias latency summaries, the latency result above uses the separate same-prompt overlap control instead. The real API benchmark also observed cold/prefix-evaluation costs; a warm greeting is not a guarantee for a new question.

Validation: **174 Python tests passed, one optional test skipped; all 35 browser tests, web build, formatting, Python lint and diff whitespace checks passed.** The final default remains one TTS worker. Full speech-turn latency still includes roughly seconds of STT; the one-second full-call target and twenty complete concurrent calls remain unverified.

The final service was restored to **one worker** and verified again after restart. Its first cold greeting reached audio in **3.94 s** while loading/warming the reply model; subsequent warm timings must not be presented as cold-start performance.
