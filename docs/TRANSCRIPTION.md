# Original-language transcription

Recording or uploading audio automatically fills **Transcript**. Choose the language actually spoken in the recording. Telugu speech should be recognized as Telugu text, not translated into English. The enrollment transcript is never sent to the assistant/LLM, translated, transliterated or corrected with string substitutions.

The recognizer explicitly uses `task="transcribe"`, the chosen source language, beam size 5, temperature zero, VAD, 15-second decoding windows and `condition_on_previous_text=False`. Per-window language detection is disabled when using the selected language, avoiding an English greeting changing the source-language token for the rest of a short recording. Only segment-boundary whitespace is trimmed; native text, names, punctuation and mixed English pass through as recognized. English-only checkpoints fail with a clear configuration error rather than silently changing recognition language. The assistant's separate generated reply is not an enrollment transcript.

The installed CTranslate2 4.9.0 engine halves its requested Whisper decode budget. Real Telugu smoke checks initially stopped at 224 text tokens, sometimes mid-character. `services/whisper_decoder.py` restores the remaining token budget while bounding prompt plus output to the model's 448-position context. It accounts for spelling-hint tokens rather than blindly doubling the context. The engine version is pinned, and regression tests reproduce its budget calculation. See [the upstream report](https://github.com/SYSTRAN/faster-whisper/issues/1248) and [engine source](https://github.com/OpenNMT/CTranslate2/blob/master/src/models/whisper.cc). Two public Google FLEURS Telugu validation clips now return their sentence endings in Telugu; spelling errors remain, and this is not a word-accuracy acceptance benchmark.

## Model and setup

The earlier CPU baseline was `Systran/faster-whisper-base`. The default installer now downloads the public multilingual CTranslate2 conversion of Whisper large-v3-turbo:

- Repository: `mobiuslabsgmbh/faster-whisper-large-v3-turbo`.
- Immutable revision: `0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf` in `configs/models.yaml`.
- Local directory: `data/models/whisper-large-v3-turbo` (ignored by Git).
- Model binary: approximately 1.62 GB; CPU `int8` inference on this laptop. The old checkpoint is retained locally and is not used after configuration changes.

Run `scripts/setup_models.py --asr`, then `scripts/configure_local.py` with the project's Python environment, and restart the API. The configuration script also expects the existing local LLM manifest. For an ASR-only installation, set `STT_BACKEND=faster-whisper`, `WHISPER_MODEL_PATH` to the downloaded directory, `WHISPER_DEVICE=cpu`, and `WHISPER_COMPUTE_TYPE=int8` in the ignored `.env`. No model token, GPU server or paid speech API is needed for this public checkpoint. The Compose API uses the same local model folder.

[OpenAI's model card](https://huggingface.co/openai/whisper-large-v3-turbo) describes the multilingual transcription model. [faster-whisper](https://github.com/SYSTRAN/faster-whisper) supplies the local inference implementation and maps its turbo alias to this converted repository. Checkpoint installation is not a native-speaker accuracy or commercial-rights sign-off.

## Names and mixed speech

Open **Recording options → Words and names (optional)** to enter up to 500 characters of correct spellings, preferably in the original script. Click **Transcribe again** to reuse the audio. The API accepts the same value as the optional `spelling_hints` multipart field and supplies it as Whisper hotwords. Hints guide the decoder; they do not force a word into a transcript or guarantee its spelling. Do not paste instructions or an unrelated expected paragraph.

Review the transcript against playback before **Save voice**. Names, dialects, rapid code switching, repetitions and noisy audio may still be wrong or omitted. A regional-language selection is a recognition hint, not an absolute guarantee of output script. Do not translate English speech into Telugu to make a reference match a Telugu label: the reference transcript must describe what was actually spoken. Automatic recognition cannot guarantee perfect verbatim matching. The user's quoted English result alone is insufficient to reconstruct the intended regional-language words.

Contract tests verify decoder settings and unchanged text across the five configured scripts, mixed English and optional hints. Their injected transcripts are test fixtures, not measured model accuracy. Real accuracy requires permissioned audio plus the speaker's exact reference transcript, scored with the existing benchmark tools.
