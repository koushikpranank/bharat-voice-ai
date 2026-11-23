# Bharat Voice AI

**Current experience:** a simplified internal team studio. See [the internal workflow](docs/INTERNAL_WORKFLOW.md): one speaker-authorization confirmation, save-and-check recording, then try the voice. Independent reviewer approval and the ten-trial activation quota are not required in internal mode.

Consent-first, self-hosted voice enrollment and conversational AI for **Hindi, Telugu, Tamil, Kannada, and Malayalam**.

**Status: development pilot.** Application implementation and model quality are tracked separately. Real cloned speech requires an authorized recording, reviewed model access, a running TTS worker, ASR, and an LLM. No language or voice is commercially approved yet.

## Local CPU voice studio

The Mac studio supports CPU-only recognition and reasoning, stock Telugu Piper voices, contextual delivery, optional bilingual Telugu/English preview voices, and Playground tuning sliders. See [CPU setup, voice selection, API options, measurements, and limitations](docs/CPU_VOICE_STUDIO.md). Bilingual pronunciation and human naturalness remain under evaluation.

## Build navigation

- [Original requirements](docs/REQUIREMENTS.md)
- [Decisions and their reasons](docs/DECISIONS.md)
- [Model feasibility](docs/MODEL_MATRIX.md)
- [Phase delivery and push ledger](docs/PHASES.md)
- [Local setup and deployment](docs/RUNBOOK.md)
- [Security and privacy](docs/SECURITY.md)
- [What works and what still needs evidence](docs/STATUS.md)
- [Scratch-model training, decisions and scaling](docs/TRAINING.md)
- [Model lab and cross-language integration](docs/MODEL_LAB.md)
- [Central speech dataset catalogue](research/DATASETS.md)
- [Human voice quality, neural vocoder and mood controls](docs/HUMAN_VOICE_AND_MOOD.md)
- [Build and use the GPU model artifact](docs/GPU_MODEL_BUILD.md)
- [Two-second Telugu delivery and local reference-voice setup](docs/VOICE_DELIVERY_AND_LOCAL_CLONE.md)
- [Choose the male or soft female Telugu voice](docs/STANDARD_TELUGU_VOICE.md)
- [Proposed contextual emotion and expressive-voice build plan](docs/EMOTION_CONTEXT_BUILD_PLAN.md)
- [Move the project and chat to an Apple-silicon Mac](docs/MAC_MIGRATION.md)
- [Continuation handoff and current project state](docs/PROJECT_HANDOFF.md)

## Open the prepared project

The local studio runs at [127.0.0.1:5173](http://127.0.0.1:5173) and the API docs at [127.0.0.1:8000/docs](http://127.0.0.1:8000/docs). The local workspace opens automatically; no browser credential or connection step is required. Full fresh-machine setup is in the runbook. Standard Telugu delivery now defaults to a brisk, warmer tone; the greeting is about two seconds. The CPU launcher can run Piper speech and optional bilingual previews. The separately configured reference-voice worker remains experimental because generated-word accuracy and speaker likeness have not passed review. Local ASR/LLM remain development candidates.


The React studio and Python API are implemented in incremental phase commits. See the phase ledger for the exact evidence and remaining gates; do not treat a commit as a model-quality approval.
