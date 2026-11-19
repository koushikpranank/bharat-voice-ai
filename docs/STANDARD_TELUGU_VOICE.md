# Standard Telugu speech

The user selected a small standard Telugu voice instead of cloning their recording. **Playground → Voice type → Standard Telugu voice** generates local speech with Piper. This machine now selects the lower-register **Venkatesh** checkpoint and defaults to **Calm** delivery. The original Padmavathi checkpoint remains available through setup. Standard speech does not require a voice profile, recording, speaker-authorization record, IndicF5 access, GPU, paid API key or cloud inference service. Text is not sent to a speech provider.

## Use

1. Open the studio, refresh the page, and choose **Telugu**.
2. Open **Playground**, select **Standard Telugu voice**, and enter Telugu text.
3. Choose **Generate speech**, play the audio, or choose **Download audio**.

Under **Delivery options**, choose **Calm** (default) or **Natural**. Calm uses a softer level, checkpoint-specific phoneme durations, short edge fades and breathing space between sentences. It preserves typed words and follows punctuation for sentence boundaries. It is a delivery preset; it does not identify the user's emotion or reproduce their speaker identity. See [acoustic comparison and tuning](VOICE_DELIVERY.md).

The selected recorded-voice profile does not determine this standard voice. **My recorded voice** remains a separate mode requiring the actual cloning worker and an approved reference. The assistant's existing cloned-voice conversation path has not been replaced by a standard voice automatically. Other languages continue to require a configured engine; the installed standard checkpoint supports Telugu only.

## One-time Windows installation

From PowerShell:

```powershell
Set-Location -LiteralPath 'C:\Bharat Voice Ai'
& '.\.venv\Scripts\python.exe' '.\scripts\setup_standard_voice.py' --voice venkatesh --restart-api
```

The installer uses the project's uv/Python environment to install `piper-tts==1.8.0`, downloads the public 60.6 MB ONNX voice plus configuration and model card into ignored `data/models/piper-te`, checks a locally generated Telugu WAV, and writes `STANDARD_VOICE_MODEL_PATH` to the ignored `.env`. The optional restart checks ownership before stopping this project's API process; it does not stop an unrelated application on port 8000. Existing ASR, LLM, secrets, speaker recordings and permissions are preserved. Refresh the browser after restart. The setup can be rerun; complete cached files are reused. No globally installed Python packages are changed.

The model repository, directory, filename and immutable revision are recorded under `standard_telugu` and `standard_telugu_lower` in `configs/models.yaml`. Use `--voice padmavathi` to select the original voice instead. Model cards are retained separately for each checkpoint. Model weights and generated speech are never committed to Git. For a manually managed server, install `services/standard_voice/requirements.txt`, set the model path, and restart its API service. The existing Docker images do not install this optional runtime automatically.

## API and behavior

Authenticated admin/operator clients can POST JSON `{"text":"నమస్కారం","language_code":"te-IN","delivery":"calm"}` to `/v1/tts/standard`. `delivery` accepts `calm` or `natural` and defaults to `calm`. The response is a directly downloadable `audio/wav`, with `X-Voice-Mode: standard`, `X-Delivery-Profile` and a model-version header. No voice ID is accepted or required, and the route does not save the result in a speaker's media library. The browser keeps its preview until replacement/navigation. This route retains API access checks and request bounds. `/v1/capabilities` distinguishes standard speech readiness from cloned-voice readiness and reports the actual configured voice name.

The Windows setup produced a non-silent 2.15-second, 22,050 Hz Telugu smoke WAV. A real request through the running studio proxy returned HTTP 200, `audio/wav`, `standard` mode and 135,212 bytes. This is operational evidence; pronunciation, naturalness and commercial release acceptance remain separate evaluation work. CPU generation uses the original checkpoint's sample rate rather than falsely reporting the cloning engine's 24 kHz rate.

## Attribution and software terms

Piper runtime is [GPL-3.0-or-later](https://github.com/OHF-Voice/piper1-gpl); source and package terms apply to redistribution. The [Padmavathi model card](https://huggingface.co/rhasspy/piper-voices/blob/7a6c333ec560f0e688371adc2fbb7bbe105028c6/te/te_IN/padmavathi/medium/MODEL_CARD) credits trainer [PravalX](https://github.com/PravalX) and the [AI4Bharat IndicVoices-R dataset](https://huggingface.co/datasets/ai4bharat/indicvoices_r), reported as CC-BY-4.0. Retain this attribution and the downloaded model card. The dataset license is not presented as independent legal clearance for every checkpoint or a commercial product release. See [Piper's own commercial-use notes](https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/COMMERCIAL_USE.md).

The [Venkatesh model card](https://huggingface.co/rhasspy/piper-voices/blob/7a6c333ec560f0e688371adc2fbb7bbe105028c6/te/te_IN/venkatesh/medium/MODEL_CARD) gives the same trainer and dataset attribution. Both checkpoints output mono 22,050 Hz audio.
