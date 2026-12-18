# CPU voice studio and bilingual previews

Updated 23 November 2026.

The studio runs locally on Apple silicon with FastAPI, React, faster-whisper, Ollama, and CPU speech synthesis. The current mixed-language experience uses either a stock Telugu Piper checkpoint or an optional Hima bilingual preview. Speech quality is under evaluation. Automatic emotion labels, native pronunciation, speaker consistency, and human naturalness require listening review.

## Fresh Mac setup

From the project root, install the locked API and speech dependencies and create local credentials once.

```bash
uv sync --frozen --extra dev --extra stt
uv pip install --python .venv/bin/python -r services/standard_voice/requirements.txt
.venv/bin/python -m scripts.bootstrap
.venv/bin/python -m alembic upgrade head
npm --prefix apps/web ci
```

Run bootstrap only when `.env` does not exist. For an existing database and encrypted recordings, restore its original `.env` and media key. See [Mac migration](MAC_MIGRATION.md) for private transfers and path conversion.

Install the two public stock Telugu voices.

```bash
.venv/bin/python -m scripts.setup_standard_voice --voice venkatesh
.venv/bin/python -m scripts.setup_standard_voice --voice padmavathi --add-only
```

For CPU recognition and reasoning, set these server-only values in the ignored root `.env`.

```dotenv
OLLAMA_CPU_ONLY=true
WHISPER_DEVICE=cpu
WHISPER_CPU_THREADS=6
WHISPER_COMPUTE_TYPE=float32
TTS_WORKER_URL=
```

Start the studio and project-specific Ollama store.

```bash
.venv/bin/python -m scripts.run_local --with-ollama --without-clone
```

If another application uses API port 8000, choose a free API port without stopping it:

```sh
.venv/bin/python -m scripts.run_local --with-ollama --without-clone --api-port 8200
```

The studio remains at `http://127.0.0.1:5173`. The launcher passes the selected API port to its private Vite proxy through `STUDIO_API_PORT`; workspace credentials stay server-side. This changes only the current launch and does not rewrite `.env`.

Keep the launcher running. Open `http://127.0.0.1:5173`. Logs are under `.local/logs`. Ctrl+C stops the child processes started by this launch. An existing service on either app port causes startup to exit with an ownership-preserving message.

For the local ASR and LLM baseline, run these in another terminal while Ollama is serving, then restart the launcher.

```bash
.venv/bin/python -m scripts.setup_models --asr --llm
.venv/bin/python -m scripts.configure_local
```

The setup checks the Ollama model digest. With `OLLAMA_CPU_ONLY=true`, reasoning and sentiment requests send `num_gpu=0`, including requests to an already-running Ollama instance. Piper loads with `use_cuda=False`. The bilingual preview explicitly selects ONNX Runtime's CPU provider. The launcher starts a new Ollama instance with the CPU library when it owns that instance. An existing Ollama store must contain the configured pinned model.

The STT extra pins PyAV 16.1.0 because PyAV 19 rejected Faster Whisper's `metadata_errors` argument on this Mac. Fresh installs need the updated lockfile.

## Optional bilingual preview

The Hima model accepts Telugu script and English Latin text in the same sentence with one selected speaker. These are separately identified pretrained voices. They have different speaker identities from Venkatesh and Padmavathi.

```bash
uv pip install --python .venv/bin/python -r services/bilingual_voice/requirements.txt
.venv/bin/python -m scripts.setup_bilingual_voice
```

Set `BILINGUAL_VOICE_MODEL_PATH` in `.env` to the absolute path of `data/models/hima-bilingual`, then restart the API. Playground adds **Bhavana** and **Srinivas** to Speaking voice. Select either and leave Voice pace at Voice default, Tone at Original tone, and the tuning sliders at their original values for a baseline comparison. The API keeps the existing Piper default until a different voice is selected.

The installer downloads revision `8fd92e3956163815892f6adcf7e3aae91e70272b` from [the Hima ONNX repository](https://huggingface.co/Prahaladha/hima-tts-nano-te-ONNX). The application verifies the reviewed runtime entrypoint's SHA-256 before importing it from local storage. The INT8 model uses four inference threads. Model files, tokenizer, reviewed runtime source, and normalization tables live together under the ignored model directory. The upstream model cards declare a custom licence category. Review the linked repository and base-model terms before redistribution or commercial deployment.

English stays in Latin script through the application frontend. Explicit pronunciation replacements must use the original word's language. For example, `UPI = U P I` spells an English abbreviation, and a Telugu word can have a Telugu spoken spelling. Replacements match complete words or phrases and leave other script content intact.

The earlier experiment that used an English speaker for English fragments has been removed from runtime routing. Piper now reads complete sentences with one checkpoint and one pace. Its Telugu checkpoints still have poor English coverage. A tempo or bass adjustment cannot establish accurate English pronunciation from those checkpoints. Use the bilingual previews for comparison and validate the actual paragraph.

## Playground controls

Original voice delivery is the initial preset. The first notch on Speaking rate and Sentence pause means use the voice's own setting. Volume, Bass, and Clarity start at zero, and Fillers starts off. Generate again after moving a slider. The displayed duration and WPM describe the generated WAV. WPM counts whitespace-delimited words and includes pauses, so comparisons across languages are approximate.

| Preset | Target rate | Initial sentence pause | Fillers |
| --- | --- | --- | --- |
| Casual conversation | 135 WPM | 150 ms | Subtle |
| News and podcasts | 120 WPM | 190 ms | Off |
| Audiobooks and storytelling | 110 WPM | 320 ms | Off |
| Movie dialogue and debates | 165 WPM | 100 ms | Subtle |

Speaking rate accepts 95–195 WPM overrides. Sentence pauses accept 60–500 ms. Volume accepts −12 to +6 dB, and Bass and Clarity accept −6 to +6 dB. Tempo adjustment uses local FFmpeg with a bounded factor of 0.5–2.0, so a requested rate may be unattainable for extreme text or voice combinations. Explicit WPM overrides also change the overall lengths of pauses. Preview the resulting audio before selecting a preset.

Fillers insert at most two short Telugu hesitations in sufficiently long passages. Subtle adds one eligible hesitation, and Occasional may add a second when the passage has at least twenty words. Turn them off for an exact read of the submitted wording. Automatic translation and colloquial rewriting are outside this control.

## Emotion and context

Auto mode distinguishes joy, excitement, sadness, anger, concern, neutral, mixed, and uncertain text. Paragraph interpretation checks sentences individually to avoid array-label misalignment observed with the small local model. The input words are preserved. Output remains subject to classification errors, particularly sarcasm, reported emotions, ambiguous context, and mixed feelings.

Playground maps each reading emotion to a delivery. Assistant interprets the user's input for an appropriate response and answers anger calmly. Manual delivery overrides inference and avoids the classification request. Piper varies its synthesis timing slightly. Both speech backends apply mild level and spectral shaping. Emotion level correction is bounded to a 0.94–1.06 gain factor. Adjacent sentence transitions use a raised-cosine envelope over up to 240 ms without overlapping speech. Strong bass boosts and extra upper-frequency damping have been removed from the default clear tone.

The bilingual adapter keeps its native pitch and pace during emotion changes. These controls shape playback dynamics and tone. Trained emotional performance and a native-listener naturalness panel remain future work.

## Assistant and transcription

Assistant includes a spoken preview using local ASR, a concise LLM reply, and the chosen stock or bilingual voice. Text replies remain available. The spoken preview handles a turn at a time and does not retain conversation history between turns. The recorded-voice session API has its own stored history and consent checks.

Quick transcription is opt-in through `quick=true` on `/v1/stt/transcribe`. For a selected input language and recordings up to eight seconds, it uses greedy decoding and a shorter encoder window containing the entire recording plus 2.5 seconds of trailing context. Longer recordings retain the full recognition path. The encoder setting is isolated with a context variable and restored after the request. Quick recognition may have different word accuracy from the full path. User corrections remain necessary.

## API additions

`POST /v1/tts/standard` accepts `voice`, `mood`, optional `tuning`, and optional `pronunciations` alongside the existing text and locale. Select `te-IN` for mixed Telugu and English. The selectable voice IDs are `venkatesh`, `padmavathi`, `bhavana`, and `srinivas`. Bilingual options require the configured model directory.

```json
{
  "text": "దయచేసి payment receipt చూడండి. మీ order number పంపండి.",
  "language_code": "te-IN",
  "voice": "srinivas",
  "mood": "auto",
  "tone": "original",
  "pronunciations": [{"word": "UPI", "say_as": "U P I"}]
}
```

`tuning` can contain `target_wpm`, `pause_ms`, `gain_db`, `bass_db`, `clarity_db`, and `fillers`. Omitting it uses the voice's normal delivery. The response is `audio/wav` with model, voice, duration, WPM, filler count, emotion, and per-sentence delivery headers. Authenticated clients need the existing bearer credential. The loopback studio supplies its credential privately through the Vite proxy.

`POST /v1/llm/respond` accepts `spoken_reply=true` for a concise spoken-response prompt. It returns text, timing, and interpreted input emotion. The frontend requests speech separately and presents the resulting WAV with playback controls.

## Measurements and current limits

Local measurements from the Apple M4 Pro with 24 GB memory on 23 November 2026 are observations for the tested inputs. Latency and throughput depend on input, model warmth, and concurrent CPU load.

| Check | Observed result |
| --- | --- |
| Earlier short CPU Piper voice turn, warm models | About 1.02–1.13 seconds from audio submission to audio ready |
| Earlier longer CPU Piper turn, warm models | About 1.41–1.62 seconds |
| Short CPU turn with automatic emotion analysis | About 1.3 seconds on the tested clip |
| Short bilingual Hima clip | 5.2 seconds of audio generated in about 1.25 seconds before model warm-up |
| Full supplied paragraph, fixed Srinivas speaker | About 58–64 seconds of generated audio depending on sentence splitting and delivery |
| Full paragraph Hima inference without the classification stage | About 4.55 seconds wall time and 26.63 seconds accumulated process CPU time for the tested male voice |
| Short standalone English test | Srinivas, Lakshmi, and Karthik matched the sentence in the local Whisper check; Bhavana substituted one word |

These comparisons used different model paths and settings. The 0.9–1.0 second voice-turn objective has not been established for the bilingual pipeline. Long paragraphs take longer to classify and synthesize. Accumulated CPU time sums work across threads and can exceed elapsed time. Browser capture delay, first audible playback, microphone operation, and native-listener word accuracy require separate measurement.

The user-reported source clip had a high bass fraction and little energy in the consonant-presence band. That measurement guided the equalization correction and does not prove a perceptual pass. Whole-paragraph ASR checks still produced word errors. The previews provide one fixed speaker and a stronger English baseline, while pronunciation, subtle emotional appropriateness, and human-like delivery remain evaluation work. No model has been promoted to commercial approval.

All private credentials, recordings, generated samples, model weights, local runtime downloads, environment files, and databases stay in ignored local storage. Recreate them with the setup commands and a permissioned data restore when needed.
