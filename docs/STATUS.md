# Delivery status — 19 November 2026

## 23 November 2026 — Current Mac CPU voice work

The Apple-silicon local studio is operational with CPU recognition, CPU-only Ollama requests, Piper speech, and optional Hima Telugu/English preview voices. Contextual delivery, subtle emotion controls, sentence-transition smoothing, tuning sliders, optional fillers, and pronunciation corrections are implemented. The default sound uses the original voice pace with minimal bass processing.

Publication checks on 23 November 2026 passed 147 Python tests with one optional research-module skip, all 32 frontend tests, the production build, Prettier checks, Python lint, the frozen lockfile check, and the frontend dependency audit. The audit reported zero vulnerabilities at this check. A new empty-database migration was also checked separately before publication.

Read [CPU voice studio](CPU_VOICE_STUDIO.md) for reproducible setup, exact model revision, API fields, measurements, and unresolved quality issues. Earlier Windows-only observations and proposed emotion phases below are historical context. The current implementation uses bounded DSP delivery controls and local text classification. Trained human-like emotional performance and native pronunciation acceptance remain outstanding.


**Voice-choice update, 20 November:** Playground now offers both Venkatesh male and Padmavathi female Telugu stock voices. The existing male default stays brisk; the female option adds a gentler pace, softer level and warmer/smoother tone with the same concise pause handling. Each selection uses a separate checkpoint and is reflected in output metadata/download labels. Both were exercised through the real studio API. See [selection, setup and measurements](STANDARD_TELUGU_VOICE.md).

**Local voice update, 20 November:** the standard Telugu greeting now measures about two seconds, with independent brisk pace and warmer/clearer tone controls. A public pretrained Telugu reference model runs on the laptop GPU, and real saved-reference generation plus encrypted-media playback were exercised through the studio. Its word-accuracy proxy still failed and voice likeness is unvalidated, so the recorded-voice option is explicitly experimental. This is separate from the scratch model below. See [measurements, decisions and setup](VOICE_DELIVERY_AND_LOCAL_CLONE.md).

**GPU build update, 20 November:** a new 4,926,393-parameter phonetic model completed 5,000 steps on the laptop GPU and was exported to `data/models/bharat-flow-v4/`. The public store now contains 2,304 clips (2.2 hours) from 157 corpus speaker groups. Independent requested-text ASR diagnostics failed on the generated samples; original and known-audio vocoder baselines were much more recognizable. Model lab displays this failure and an explicitly experimental preview. Human-like cloning, Hindi and learned emotional speech remain unachieved. See [the model artifact, build commands and measured result](GPU_MODEL_BUILD.md).

**Human voice and mood update, 20 November:** the new 24 kHz pilot uses a larger 499-clip public seed and a compatible pretrained neural vocoder, checked on real known speech. Training now uses bounded feature caching and balanced language/speaker sampling. The studio includes local text sentiment, explicit mood overrides, stock-voice delivery controls and assistant tone guidance. Hindi training, learned expressive speech, human-like quality and cross-language identity acceptance remain unachieved. See [what changed, why and how to reproduce it](HUMAN_VOICE_AND_MOOD.md). No paid GPU has been provisioned.

**Earlier multilingual research extension:** the initial 400,545-parameter acoustic prototype completed 500 optimizer steps with the legacy 16 kHz/Griffin-Lim pipeline. Its checkpoints remain available locally. The compatible pretrained GPU comparison worker is prepared but not run.

**20 November update:** standard Telugu speech is now available independently of IndicF5 through Playground's **Standard Telugu voice** mode. The local Piper checkpoint generated a real smoke WAV, and its API returned downloadable audio through the studio proxy. This is a standard voice, not a clone of the user's recording; the cloned-voice acceptance gate below remains open. Recognition now uses a larger public multilingual model and preserves source-language text, with real Telugu output checked but exact word accuracy still unvalidated. See [standard speech](STANDARD_TELUGU_VOICE.md), [transcription](TRANSCRIPTION.md) and the current [change log](CHANGELOG.md); historical phase evidence below predates these fixes.

**Workflow update:** the current browser studio is simplified for internal use. Independent reviewer verification and the ten-trial activation requirement are replaced by one speaker-authorization confirmation and automatic audio checks. Draft exports work without that confirmation. See `docs/INTERNAL_WORKFLOW.md`; historical phase descriptions below document the original reviewed implementation. Model access/hardware and real speech-quality limitations remain unchanged.

## Current decision
**Development pilot delivered. Commercial release and real cloned-voice end-to-end acceptance are NOT approved.** Implementation snapshots exist for phases 0–8, but the guide's evidence-based exit gates are not passed merely by writing code.

Private repository: https://github.com/koushikpranank/bharat-voice-ai

Local studio: http://127.0.0.1:5173 — API docs: http://127.0.0.1:8000/docs

## Built and available
- React/TypeScript/Tailwind studio: workspace, consent enrollment, browser recording/upload, exact transcript confirmation, reference library/QC, speech playground, listening review, text preview, conversation controls and connection/audit views.
- FastAPI/Pydantic API: scoped roles, five locales, voice lifecycle, independent consent review with private evidence inspection, export/revoke/delete, encrypted media and expected trial text, private playback, model adapters, trials, activation, STT, text reasoning, sessions and metrics.
- Complete-turn orchestration: STT → LLM → selected same-language reference TTS, bounded session context, short-lived one-use WebSocket tickets, interruption invalidation, stage timing and failure reporting. Automated end-to-end contract coverage uses test-only providers; this is not proof of real cloned speech.
- Model worker/source pins, local CPU ASR and digest-checked small Ollama LLM candidate, draft ten-sentence packs per locale, WER/CER/latency harness, human panel scorer, maintenance and deployment scripts, local Compose topology and operations documentation.
- A useful **Telugu pilot** draft profile was created through the real browser UI. Speaker reference is explicitly pending verification. It has no consent, recordings or activated identity. No permission was fabricated and no microphone capture was performed.

## Verified evidence
- Local API/security suite: 32 passing tests before final private-evidence inspection, plus the added evidence inspection/tenant isolation case (targeted enrollment suite: 5 passing). Final CI runs the complete 33-case suite.
- The phase 7 GitHub run passed both API and web jobs: https://github.com/koushikpranank/bharat-voice-ai/actions/runs/44569674522. The final phase's CI is linked from the repository Actions page after push.
- Patched Vite 6.4.6 production build, TypeScript compile, Prettier checks and full frontend dependency audit pass; audit reported zero vulnerabilities at verification time.
- Alembic upgrade and metadata drift check pass locally. `docker compose config --quiet` passes. Docker engine is stopped; container builds and live PostgreSQL/S3 integrations were not run.
- Browser verification: authenticated connection and configured/unverified provider indicators, creation of the consent-missing Telugu draft with disabled recording, real Telugu text-preview response, desktop and small-screen layout checks. Browser artifacts: `docs/assets/studio-desktop.jpg` and `studio-mobile.jpg`.
- Whisper base loaded on CPU and rejected silence. That is a load-path check, not speech-accuracy evidence. The first local Qwen Telugu response took about 44.7 seconds including a roughly 42-second model cold start; a later browser reply took about 9.2 seconds. These responses do not establish fluent Telugu or the desired real-time latency. No voice-quality scores were invented.

## Gates still open
1. **Model access and voice permission:** the user does not have gated AI4Bharat access or a GPU server. The user must review Hugging Face access terms themselves. No consented reference recording is available. IndicF5 has not generated actual cloned speech here.
2. **Hardware and real model validation:** run the isolated TTS environment, choose a model/hardware combination that meets native-language and latency requirements, and benchmark cold/warm operation. The local 1.7B LLM is a development candidate and its Telugu output needs improvement/review. The 4 GB GPU is not assumed sufficient for all models.
3. **Audio science and language quality:** full Silero/Librosa execution, calibrated speaker embeddings, multi-speaker detection, validated per-language alignment, native-speaker identity/pronunciation/naturalness panels, noise/code-switching and five-language STT/TTS acceptance remain pending. Basic RMS fallback is transparently labeled.
4. **Real-time capabilities:** automatic VAD/turn detection, partial ASR, WebRTC/LiveKit, native streaming TTS, learned prosody, phrase-join A/B proof, real-device first-audible/barge-in timings and five concurrent live GPU sessions are not implemented or validated in this pilot.
5. **Production operations:** cloud deployment, OIDC/MFA/reviewer lifecycle, immutable audit sink, key rotation, backup/versioned-object deletion validation, GPU queue/autoscaling, deployed OTel/Grafana dashboards, external retention scheduling, business-system integrations and legal/commercial sign-off remain required. Telephony, billing and fine-tuning remain later scope as in the guide.

## Immediate next action
Follow `docs/RUNBOOK.md` to obtain reviewed IndicF5 access and run its worker, then enroll a genuinely consenting Telugu speaker. Use the ten held-out trials and record human judgments. A text preview or synthetic test tone must never be described as a successful voice clone.

## Where the decisions live
`docs/DECISIONS.md` explains the architecture and tradeoffs. `docs/PHASES.md` records exactly what was pushed. `docs/SECURITY.md` separates implemented safeguards from production prerequisites. The original guide remains unchanged in `docs/REQUIREMENTS.md`.
