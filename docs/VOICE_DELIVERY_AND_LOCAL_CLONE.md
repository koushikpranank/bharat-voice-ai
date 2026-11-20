# Faster Telugu delivery and the local reference voice

The standard Telugu greeting is now about two seconds. Recorded-voice synthesis also runs through a real local GPU model, but its generated-word accuracy and speaker likeness have not passed quality review. These are separate results.

## What changed and why

The previous Venkatesh calm profile used a 1.55 duration scale and added long pauses. The requested sentence, `నమస్కారం, మీకు ఎలా సహాయం చేయగలను?`, measured 3.771 seconds. Calm delivery now uses shorter boundaries, removes excess quiet edges with speech margins, and defaults to a 1.4 pace multiplier. Five independent generated clips measured 1.984, 2.019, 1.985, 1.907 and 1.997 seconds. A live studio request measured 2.042 seconds. These numbers describe audio duration; generation latency is separate.

The deeper/clear tone adds a modest low-mid and presence lift, with peak headroom. It preserves fundamental pitch, sample rate and duration. Keeping the lower-register Venkatesh checkpoint and applying mild equalization avoids speeding playback in a way that raises pitch. It does not establish perfect Telugu pronunciation. The independent recognizer still reported spelling/word differences.

Playground → **Delivery options** offers Brisk, Balanced and Measured pace, plus Deeper and clear or Original tone. Pace and tone apply even when automatic mood selects a delivery style. The submitted words are unchanged. No sentence is hard-coded, truncated or replayed to meet a timer.

## What the recorded-voice path actually uses

The earlier clone route had no worker URL or key. Added a separate, private, loopback worker using the public pretrained [F5-TTS Open Bible Telugu model](https://huggingface.co/multilingual-tts/F5-TTS-OpenBible-Telugu/tree/5b28eaae844fd6d1ac5fa79ff88e490172a2d226), revision `5b28eaae844fd6d1ac5fa79ff88e490172a2d226`. Its model card identifies Telugu reference-conditioned generation and CC BY-SA 4.0. The original model was trained by its publisher; it is **not our scratch model** and does not repair or replace the failed Phase 14 acoustic artifact.

Inference uses F5-TTS 1.1.22 and the matching [MIT-licensed Vocos 24 kHz vocoder](https://huggingface.co/charactr/vocos-mel-24khz/tree/0feb3fdd929bcd6649e0e7c5a688cf7dd012ef21). Model and vocoder checkpoints are pinned and SHA-256 checked. No gated-model mirror or downloaded remote model code is used. The native Telugu vocabulary is retained; this worker does not implement Hindi, Kannada, Malayalam or Tamil cloning.

The 5.374 GB training archive includes optimizer state. CPU memory mapping loads only EMA inference weights into the existing CUDA environment; the measured inference test reserved 815,792,128 bytes of GPU memory on the laptop's 4 GB RTX 3050. The CPU studio environment stays separate. F5 imports several upstream training dependencies even during inference; the separate requirements list pins those exercised imports without installing the upstream Gradio application.

A complete authorized 3–10 second reference and its saved transcript go to the worker. Quiet reference edges are trimmed in memory with an 80 ms margin; internal pauses and the stored recording/transcript are preserved. This prevents padding from inflating the duration estimate. Only the newly generated continuation is decoded and returned. There is no standard-voice fallback inside cloning.

## Measured result and remaining quality gap

Two real reference-conditioned outputs were generated using the existing authorized profile. Initial generated durations were 2.571 and 3.221 seconds, taking 8.13 and 4.90 seconds after a 28.22-second model load. The recognizer omitted/repeated words on the greeting and omitted a leading word on the other sentence. Removing quiet reference edges reduced the greeting to 2.187 seconds; an independent check still did not recover the complete requested greeting. This is a failed word-accuracy proxy, not proof of exactly which sounds a native listener will hear.

The complete studio request → chosen encrypted reference → GPU worker → encrypted generated media → authenticated playback path returned HTTP 200. The recorded-voice greeting lasted 2.187 seconds and that warm end-to-end request took 4.30 seconds. This verifies the implementation runs. It **does not validate speaker identity, pronunciation, emotional expression or human-like quality**. Playground labels recorded-voice generation experimental and asks the listener to check the words and likeness. Standard speech remains independently available.

For a stronger reference, use clear Telugu speech with an exact transcript, one speaker, little background noise and natural delivery. A better reference may help; it is not a promise that this pretrained model will meet the quality goal. Native listening and held-out sentence tests are still required. Cross-language identity preservation and learned emotional speech remain unfinished research requirements.

## Repeat the standard-voice check

From the project root:

```powershell
.\.venv\Scripts\python.exe -m scripts.check_voice_delivery --repeats 5
# Optional independent local recognition, not a substitute for native listening:
.\.venv\Scripts\python.exe -m scripts.check_voice_delivery --repeats 1 --asr
```

Audio and measurements go to ignored `.local/delivery-check/`. The API returns actual audio duration, pace and tone headers. First-use model loading can take longer than warm generation.

## Prepare and start the reference worker

The local assets are already installed and verified on this machine. For a fresh setup with the project's Python/uv tools:

```powershell
.\scripts\setup_local_clone.ps1 -Download
.\scripts\start_clone_worker.ps1
# Wait for .local/logs/clone.err.log to show "Application startup complete".
.\.venv\Scripts\python.exe -m scripts.configure_local_clone --connect
.\scripts\restart_api.ps1
```

`setup_local_clone.py` without `--download` verifies existing assets. It writes an ignored source receipt. A private worker key is generated in `.env` and never printed or passed on the command line. The worker binds `127.0.0.1:8001`, serializes GPU inference and makes no model-hub calls during serving. `start_clone_worker.ps1 -Restart` checks project ownership, including processes still loading the model, before stopping anything. Normal `scripts/start.ps1` also starts this worker when the local backend is configured.

In the studio, choose Telugu, your saved profile and **My recorded voice — experimental**. Generation uses the selected profile's reference; downloaded WAVs stay separate from standard speech. Unsupported languages, incomplete/silent references and unsupported characters produce actionable errors rather than silently substituting another voice. Private recordings, generated media, weights, credentials and environments remain excluded from GitHub.

## Software verification

The final complete Python suite passed 150 tests; all 32 frontend tests, the production build, formatting, Python lint, whitespace checks and PowerShell parsing passed. New tests exercise conservative reference cleanup, private worker access, exact text/reference transport, pace forwarding and rejection of untrained languages. Real GPU inference and the live studio/media path were checked separately. No browser visual inspection or native speaker quality approval was performed. [Aggregate measured evidence](../evaluations/phase-15-local-voice.json) is versioned without private recordings or transcripts.
