# Bharat Voice AI — continuation handoff

## 23 November 2026 — Current Mac CPU voice work

The Apple-silicon local studio is operational with CPU recognition, CPU-only Ollama requests, Piper speech, and optional Hima Telugu/English preview voices. Contextual delivery, subtle emotion controls, sentence-transition smoothing, tuning sliders, optional fillers, and pronunciation corrections are implemented. The default sound uses the original voice pace with minimal bass processing.

Read [CPU voice studio](CPU_VOICE_STUDIO.md) for reproducible setup, exact model revision, API fields, measurements, and unresolved quality issues. Earlier Windows-only observations and proposed emotion phases below are historical context. The current implementation uses bounded DSP delivery controls and local text classification. Trained human-like emotional performance and native pronunciation acceptance remain outstanding.


Updated: 21 November 2026. This is a project-state summary, not a substitute for the full conversation or an instruction to repeat completed work.

## Current user request

Move the Windows project and its conversation to an Apple-silicon Mac. Codex is installed there with the same account; the user reports the Mac is connected. Restore the private transfer first, rebuild native dependencies and verify real Mac operation. Do not start implementing emotional speech merely because its plan is included.

## Source and working experience

- Private repository: `https://github.com/koushikpranank/bharat-voice-ai`.
- Original Windows folder: `C:\Bharat Voice Ai`; source chat title: **Build and publish project in phases**.
- React/Vite studio on `127.0.0.1:5173`, FastAPI on `127.0.0.1:8000`, optional Ollama on `127.0.0.1:11434`, reference-voice worker on `127.0.0.1:8001`.
- Internal studio: one speaker authorization, automatic recording QC, editable native-language transcripts, no browser credential/Connect screen. Server-side workspace credentials and encrypted media remain required internally; do not expose them to browser code.
- Telugu is the first validation language. Transcription uses local faster-whisper large-v3-turbo CPU/int8 with explicit transcription, not translation. It can still make word errors; preserve user edits and original language.

## Completed milestones

Phase 16 (`b1f802c`, tag `phase-16-selectable-telugu-voices`) is the most recent voice-feature release. Playground offers Venkatesh male and Padmavathi female stock Telugu voices with separate checkpoint caches and per-request selection. Male remains the default at 1.4 pace; female defaults to 1.15 with softer level, warmth and mild high-frequency smoothing. Both share concise pauses. Selection clears old audio; output/download labels identify the actual selected voice. Measured greetings were about 1.97 seconds male and 2.97 seconds female. These are stock voices, not personal clones.

Phase 15 connected the public pretrained F5 Open Bible Telugu model plus Vocos to real saved-reference generation/storage/playback. Its requested-word recognition proxy failed and speaker likeness remains unvalidated; the UI marks it experimental. It is Telugu-only. Do not call this model our scratch training, treat neutral fallback as learned emotion, or replace a clone silently with stock speech.

Phase 14 built `data/models/bharat-flow-v4/model.pt`: 4,926,393 parameters, 5,000 CUDA steps, SHA-256 `37d5c71ba2c881601cd0b5ba77f7a1b738534c4effcc50648a31de6706c99a94`. The 2,304-clip public corpus covers Telugu, Kannada, Malayalam and Tamil; Hindi is untrained. Its generated speech failed independent requested-text checks. The artifact and research preview are inspectable, not approved for real voice use. See `docs/GPU_MODEL_BUILD.md`.

Before migration additions, 154 Python tests, 32 frontend tests and GitHub CI passed. Migration-specific checks and native Mac results must be reported separately. Windows CUDA timing/memory measurements do not establish Mac performance.

After migration additions, the complete Windows suite passed 159 Python tests; all 32 frontend tests, production build, formatting/lint, frozen lock and shell syntax checks also passed. Native Mac results remain pending.

## Latest feature request awaiting implementation

The user wants contextual emotional delivery: happy/full, sad/soft and lower, angry/firmer and somewhat higher, with changes at the appropriate places in a passage. The reviewed proposal is `docs/EMOTION_CONTEXT_BUILD_PLAN.md`, covering proposed Phases 17–20: span-level contextual understanding, local audible controls, natural transitions/acceptance, then learned expressive-model/data work if needed. **This is a plan only.** The current app still uses whole-message positive/negative/neutral/uncertain sentiment and coarse calm/warm/empathetic presets.

The user values clear explanations, reasons for decisions, clean UI, phased commits/tags and organized documentation. Continue concrete authorized work without repetitive permission questions. No paid GPU or acceptance of gated model/data terms has been authorized. Respect original source terms and do not bypass gates with mirrors.

## Migration material

Read `docs/MAC_MIGRATION.md`. The private archive contains a Git bundle, a consistent SQLite/media snapshot with the original `.env`, downloaded models, research artifacts/corpora, useful local diagnostics, a readable visible-message backup and available original inputs. It omits Windows virtual environments, dependency caches, test scratch directories and app authentication stores.

Keep `.env` with the database/media: its MEDIA_KEY decrypts the saved audio. Preserve credentials rather than bootstrapping new keys over an existing database. Never commit the private archive, chat export, recordings, models or secrets.

Mac support adds native dependency/setup and launch helpers, path rebasing, runtime relocation of Windows corpus paths without rewriting manifests, and selectable CUDA/MPS/CPU reference inference. MPS uses float32; existing CUDA continues using float16. Native MPS generation, Mac microphone capture and timing still need verification on the actual Mac. If it fails, preserve the error and test explicit CPU inference; do not claim success from device-selection unit tests.

## Suggested first prompt on the Mac

“Read docs/PROJECT_HANDOFF.md and docs/MAC_MIGRATION.md. Restore the private transfer without changing its encryption key, set up native Apple-silicon dependencies, and verify both stock Telugu voices, recording/transcription, the assistant and optional MPS reference worker. Keep the emotional-speech document as a plan until I ask to build it. Report actual Mac results and retain the existing quality limitations.”
