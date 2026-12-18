# CPU bilingual TTS: call-agent production plan

Assessment date: 23 November 2026. Requested pilot: **20+ simultaneous calls**, with **about $25/month for TTS compute**. STT, the reply LLM, telephony, gateway hosting and any shared infrastructure are separate costs.

Implementation update: the isolated worker, phrase transport, scheduler, cancellation and local integration are now implemented. See [the operating guide and comparison](ISOLATED_CPU_TTS.md). This document retains the original assessment baseline; Render deployment was subsequently deferred by the user.

## Decision

Retain the current Hima INT8 bilingual model and selected speaker. Its short-utterance performance makes it a promising pilot candidate. The current application needs a dedicated serving path before release for 20 concurrent calls. Local measurements do not establish Render capacity, and the $25 target leaves little room for bursts or redundancy.

Optimizing the serving process offers the best chance of preserving the voice. Two different Piper checkpoints would introduce different speaker identities. Crossfades can smooth boundaries but cannot establish identical pronunciation, accent and timbre across independent models.

## Measured baseline

Hardware: Apple M4 Pro, 12 logical CPUs, 24 GB RAM. These are local CPU measurements; Linux Render performance remains unmeasured. Warm timing excludes model download and service startup. Memory is process RSS, rather than model file size or a full deployment memory limit.

| Test | Result | Interpretation |
| --- | --- | --- |
| Downloaded bilingual assets | About 103 MB on disk | Runtime memory is substantially larger |
| Default four-thread runtime, 63.48 seconds of paragraph audio | 4.60 seconds wall time; 26.92 CPU-seconds; peak 3,153 MiB RSS | This workload exceeds a 2 GB service's memory |
| One-thread runtime, same paragraph | 6.01 seconds wall time; 5.98 CPU-seconds; peak 3,150 MiB RSS | About 78% less CPU work, about 30% longer generation; thread count alone barely changes peak RAM |
| Experimental short chunks plus allocator changes, paragraph | 7.31 seconds wall time; 7.25 CPU-seconds; peak 1,295 MiB RSS | Lower memory, but output changed to 59.99 seconds and requires listening review |
| One-thread short bilingual reply, 2.88 seconds of audio | Median 0.274 seconds generation; peak 517 MiB RSS | Promising for a bounded short-phrase worker; long-running memory remains unverified |
| Three short phrases, four versus one thread | Same sample lengths; maximum sample differences 0 to 2.39e-7 | Thread tuning retained effectively identical audio in this small comparison |
| Current HTTP endpoint, one short reply | About 0.253 seconds | Full WAV completion, manual calm delivery, local network |
| Same endpoint, 20 simultaneous short replies | Median 2.238 seconds; p95 4.090 seconds; maximum 4.300 seconds | Serial queueing dominates burst latency |

The short test used default ONNX allocation with one thread. Its harness emitted `low_memory` and `compact` labels, but those options were not applied on that path. Only the separate compact paragraph experiment changed allocator and chunking. Short-test memory sampling overlapped a brief HTTP load test; repeat in an isolated Linux container before sizing production.

The earlier 8.3% CPU figure averages over all twelve logical CPUs. It represents roughly one busy core during generation. On a one-vCPU host, comparable inference could occupy almost all available CPU. CPU-seconds per audio-second is a more useful capacity measure.

Raw local evidence is under the ignored `.local/resource-check/` directory: `results.json`, `compact-results.json`, `short-call-results.json`, `call-readiness.json`, `thread-audio-comparison.json`, `http-concurrency.json`, and `http-20-concurrency.json`. The HTTP burst used the existing four-thread application, a repeated 2.88-second reply, manual calm delivery, and no emotion-classifier request. It measures a synchronized burst, rather than a realistic long-duration call distribution.

## Findings in the current code

- `services/bilingual_voice/model.py` caches one Hima runtime, selects INT8 CPU inference and hardcodes four threads. The runtime generates a complete utterance before returning audio.
- `services/standard_voice/library.py` serializes synthesis through one shared `asyncio.Lock`. Additional requests wait without a bounded latency budget.
- `apps/api/synthesis.py` returns a complete WAV. Passage synthesis finishes sentence processing before the response becomes available.
- Automatic emotion analysis can invoke a local LLM for each sentence, adding work outside these manual-calm benchmarks.
- Cancelling the coroutine waiting for `asyncio.to_thread` does not interrupt an already running inference. Playback cancellation and compute cancellation need separate handling.
- The downloaded runtime accumulates latent frames before decoding an utterance. Wrapping the existing complete WAV in an HTTP streaming response would still wait for that generation.
- `infra/Dockerfile.api` installs the broader API/STT environment and does not provision the optional Hima voice. A dedicated TTS image and model-ready health check are required.

## Proposed deployment

```mermaid
flowchart LR
    Caller[Telephone caller] <--> Gateway[Call gateway: audio, VAD and interruptions]
    Gateway --> STT[Streaming STT]
    STT --> LLM[Reply LLM: text clauses and delivery hint]
    LLM --> Queue[Bounded fair TTS scheduler]
    Queue --> Cache[Approved phrase cache]
    Queue --> Voice[Warm CPU Hima worker]
    Cache --> Gateway
    Voice --> Gateway
```

Build a small TTS service containing ONNX Runtime, the pinned bilingual assets, text normalization, the existing subtle delivery controls, and transport code. Start one process with one cached model and one inference thread on the one-vCPU pilot. Keep STT, Ollama/the reply LLM, cloning, training, research and studio UI in their own services or development environment. Existing project features can remain available outside the TTS deployment.

Use a Render private service if the call gateway is on the same private network; otherwise use an authenticated public web service. Render background workers cannot receive incoming network requests. See [Render private services](https://render.com/docs/private-services).

### Preserve the voice

Freeze model revision `8fd92e3956163815892f6adcf7e3aae91e70272b`, asset checksums, selected speaker, tokenizer, normalization, seed/sampler settings, pronunciation overrides and approved DSP settings. The current wrapper uses seed 1729 and checks the reviewed runtime source hash.

Keep Telugu script and English words in their respective scripts and retain one speaker across both languages. Save reference audio covering mixed sentences, names, amounts, dates, identifiers and emotional transitions. Compare every optimization against this reference set with Telugu/English listeners. Thread tuning has encouraging numerical evidence; phrase segmentation and telephony encoding can still change perceived delivery.

The [publisher's model card](https://huggingface.co/Prahaladha/hima-tts-nano-te) describes Telugu/English input and reusable voices. It lists the license as `other`; confirm the applicable commercial hosting terms with the publisher before public commercial release.

### Reduce CPU and memory

1. Make the thread count configurable and benchmark one thread first. Disable idle thread spinning where beneficial. ONNX provides these controls; measure the latency tradeoff using its [threading documentation](https://onnxruntime.ai/docs/performance/tune-performance/threading.html).
2. Bound generation to short natural phrases. Begin with roughly 60–100 characters as an experimental soft limit, splitting at natural boundaries while preserving complete words, names and identifiers. Tune by audio duration and Telugu grapheme boundaries. Hold at most one or two phrases ahead of playback.
3. Send each completed phrase as soon as it is ready. This reduces first-audio delay and bounds buffers. True decoding of partial latent sequences requires a separate model/codec investigation and audio-quality validation.
4. Reuse the reply LLM's validated delivery hint, with a calm fallback, instead of running another emotion LLM for every sentence. Retain subtle, smoothly changing emotion parameters.
5. Cache approved greetings and repeated prompts. Include model, voice, text normalization, delivery, pronunciation and codec settings in the cache key. Isolate personalized content by tenant with bounded retention. Measure the actual cache hit rate.
6. Evaluate allocator changes separately. Their effect depends on workload; the compact experiment combined multiple changes and altered timing. Keep an optimization only after measuring memory and listening quality.

The model is already INT8. Further quantization, pruning, distillation, a replacement voice, or aggressive DSP needs separate quality acceptance. A **20 MB total process** target is incompatible with the measured current stack. Small per-call audio buffers are feasible: two seconds of 24 kHz mono PCM16 is about 96 KB before transport overhead.

### Schedule fairly and support interruptions

Introduce call ID, turn ID and phrase sequence numbers. Allow one pending phrase per call, prioritize first replies fairly, expire stale work, and impose a bounded queue deadline. A per-call one-job limit must be combined with a global queue bound; twenty pending jobs can still miss the latency target.

On caller interruption, immediately clear playback at the gateway, invalidate the old turn, remove its queued phrases, and add cooperative cancellation checks between generation frames and phrases. Already executing ONNX calls will finish before their next check. Drop late audio for invalidated turns. Measure both playback-stop latency and compute-release latency.

Begin with one active synthesis job per one-vCPU worker. Allowing twenty Python tasks to infer at once can increase contention and memory. Additional cores or replicas should raise capacity only after a controlled load test. Overload handling must cap admitted active calls or give an explicit service response; repeated fillers cannot solve queue overload.

## Capacity and the $25 target

For planning:

`required cores ≈ concurrent calls × bot-speaking fraction × (1 − cache hit rate) × CPU-seconds per audio-second ÷ target utilization`

The one-thread paragraph tests used about 0.094–0.121 CPU-seconds per audio-second. With twenty calls, a 40% bot-speaking fraction, no cache hits, and a 60% utilization target, the estimate is **1.25–1.61 comparable CPU cores**, before gateway/serialization overhead. These are illustrative Mac-derived estimates. Frequent short phrases and different Linux CPUs may change them substantially. At the default four-thread setting, measured CPU work is much higher.

Twenty connected calls is different from twenty simultaneous synthesis requests. Average compute can be sufficient while synchronized greetings or turn endings cause unacceptable delays. Both sustained duty-cycle and burst scenarios need testing. The current endpoint failed the burst target locally.

Render's [published compute table](https://render.com/articles/set-up-self-hosted-github-actions-runners-on-render) lists one CPU/2 GB at $25/month and two CPUs/4 GB at $85/month. Reconfirm the dashboard price before purchasing. One $25 instance is a useful pilot candidate after bounded-phrase optimization; it provides no redundant capacity. The measured paragraph path exceeds its RAM. Passing a short test does not establish memory stability over a day of calls.

If twenty calls fail the Linux load test, the choices are a lower admission limit, a measured improvement in cache/work per call, or more compute. For example, two $25 instances would provide two separately billed model copies for about $50 compute; whether this beats a larger instance depends on measured request distribution and memory. Each replica needs its own model memory. Twenty-plus calls has no supported upper bound until measured.

Budget actual call hours and outbound audio as well. At 24 kHz PCM16, twenty calls with 40% bot speech would send about 995 GB in a 30-day continuously busy month. At 8 kHz mu-law the audio payload would be about 166 GB. Protocol overhead is additional; private TTS-to-gateway traffic and public gateway-to-provider traffic have different billing paths. Peak concurrency alone does not determine monthly cost.

Render bills replicas individually, requires a Pro workspace or higher for autoscaling, and prevents multi-instance scaling with an attached persistent disk. Use immutable model assets in the image or verified startup provisioning, plus warm spare capacity when budget permits. See [Render scaling](https://render.com/docs/scaling).

For audio transport, implement keepalives, reconnects and deployment draining. A reconnected WebSocket may reach another instance, so keep call state in the gateway/shared store rather than relying on a TTS process. Public WebSocket audio contributes to outbound bandwidth. See [Render WebSockets](https://render.com/docs/websocket).

## Release gates and implementation sequence

These are proposed acceptance targets requiring validation on the actual Linux service and telephone codec:

| Measure | Initial release target |
| --- | --- |
| Caller finishes speaking to first audible response | p95 at or below 1 second, including STT endpointing, LLM, queue, TTS and network |
| Warm first TTS phrase ready, including queue | p95 at or below 500 ms |
| TTS queue wait | p95 at or below 100 ms |
| Playback stops after detected interruption | p95 at or below 150 ms |
| Cancelled generation releases CPU | p95 at or below 300 ms; revise if frame/decode bounds prevent it |
| Memory | Stable over a 1–4 hour representative soak, with explicit headroom below the container limit and no OOM |
| Pronunciation and identity | Native listener acceptance of the mixed-language reference set; correct critical amounts and identifiers |

Implement and validate in this order:

1. Freeze the voice reference set; add separate generation, queue, memory, CPU and cancellation metrics.
2. Build the isolated one-thread TTS image, model warmup/readiness, configurable limits and pinned verified assets.
3. Add bounded fair scheduling, phrase delivery, turn invalidation and cooperative cancellation.
4. Integrate the gateway's STT/LLM stream, mild delivery metadata and final telephone-codec conversion. Keep a 24 kHz reference master and resample once at the transport boundary. Telephone bandwidth can alter perceived voice quality.
5. Run isolated Linux tests at 1, 5, 10, 20 and higher calls: cache off/on, realistic conversation duty cycles, synchronized bursts, interruptions, repeated long input, reconnects and deployment shutdown. Record p50/p95/p99, CPU-seconds/audio-second, queue age, RSS/high-water memory, audio gaps and failures.
6. Set the admitted call limit from the passing result, stage real calls, and expand capacity only while those gates hold. A public paid rollout also needs confirmed model-hosting rights.

This assessment includes local benchmarks and a deployment design. Production scheduling, cancellation and phrase transport remain implementation work; Render performance and costs remain to be validated on the selected service.
