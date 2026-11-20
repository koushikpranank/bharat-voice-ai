# Standard Telugu speech

**Playground → Voice type → Standard Telugu voices → Speaking voice** offers two local Piper checkpoints. **Venkatesh — clear male** keeps the existing brisk, lower-register delivery and remains the default. **Padmavathi — soft female** adds gentler pacing, a slightly softer level, low-mid warmth and mild high-frequency smoothing while retaining the presence band for articulation. Both are installed and selectable without replacing the other. Standard speech does not require a voice profile, recording, speaker-authorization record, IndicF5 access, GPU, paid API key or cloud inference service. Text is not sent to a speech provider.

## Use

1. Open the studio, refresh the page, and choose **Telugu**.
2. Open **Playground**, select **Standard Telugu voices**, choose Venkatesh or Padmavathi under **Speaking voice**, and enter Telugu text.
3. Choose **Generate speech**, play the audio, or choose **Download audio**.

Selecting a voice loads its own defaults: Venkatesh uses Brisk (1.4) and Padmavathi uses Balanced (1.15), both with the warmer/clearer tone. The female option's gentler pace provides more room for articulation. Under **Delivery options**, either voice can use Brisk, Balanced or Measured pace and Original or Deeper and clear tone. Explicit pace/tone apply with every mood. Calm uses the same concise sentence-gap handling, 60 ms speech margins and 6 ms edge fades for both voices. Tone processing preserves fundamental pitch and audio duration; it does not turn the male checkpoint into a female voice. The submitted words stay unchanged. See [timing and delivery decisions](VOICE_DELIVERY_AND_LOCAL_CLONE.md).

Voice selection clears the old preview, and the next result/download is labeled with the voice that actually generated it. Each checkpoint has a separate lazy model cache; no server restart is needed when switching. A missing checkpoint produces an installation hint and never silently substitutes the other voice. Settings reports availability for each option separately.

The selected recorded-voice profile does not determine this standard voice. **My recorded voice** remains a separate mode requiring the actual cloning worker and an approved reference. The assistant's existing cloned-voice conversation path has not been replaced by a standard voice automatically. Other languages continue to require a configured engine; the installed standard checkpoint supports Telugu only.

## One-time Windows installation

From PowerShell:

```powershell
Set-Location -LiteralPath 'C:\Bharat Voice Ai'
& '.\.venv\Scripts\python.exe' '.\scripts\setup_standard_voice.py' --voice venkatesh --restart-api
# Add the female option while keeping the existing default:
& '.\.venv\Scripts\python.exe' '.\scripts\setup_standard_voice.py' --voice padmavathi --add-only --restart-api
```

The installer uses the project's uv/Python environment to install `piper-tts==1.8.0`, downloads the public 60.6 MB ONNX voice plus configuration and model card into ignored `data/models/piper-te`, and checks a locally generated Telugu WAV. It writes the appropriate `STANDARD_MALE_VOICE_MODEL_PATH` or `STANDARD_FEMALE_VOICE_MODEL_PATH` to the ignored `.env`. Without `--add-only`, it also changes `STANDARD_VOICE_MODEL_PATH`, which controls the default choice. The optional restart checks ownership before stopping this project's API process; it does not stop an unrelated application on port 8000. Existing ASR, LLM, secrets, speaker recordings and permissions are preserved. Refresh the browser after restart. The setup can be rerun; complete cached files are reused. No globally installed Python packages are changed.

## Measured voice-choice check

Real studio requests with the same greeting produced 2.972 seconds for Padmavathi at its Balanced default and 1.971 seconds for Venkatesh at its existing Brisk default. A two-sentence female sample measured 4.339 seconds. All three returned the requested checkpoint in response metadata, finite 22,050 Hz PCM audio and zero samples near full scale. Independent recognition on both female samples returned spelling/punctuation differences; it was not a native pronunciation pass. Local samples are saved under ignored `.local/voice-options-phase16/`. These checks establish functioning selection and clean output, not native-listener approval of sweetness, relaxation or perfect pronunciation. Those are listening judgments.

```powershell
.\.venv\Scripts\python.exe -m scripts.check_voice_delivery --voice padmavathi --output .local/female-voice-check
.\.venv\Scripts\python.exe -m scripts.check_voice_delivery --voice venkatesh --output .local/male-voice-check
```

The model repository, directory, filename and immutable revision are recorded under `standard_telugu` and `standard_telugu_lower` in `configs/models.yaml`. Use `--voice padmavathi` to select the original voice instead. Model cards are retained separately for each checkpoint. Model weights and generated speech are never committed to Git. For a manually managed server, install `services/standard_voice/requirements.txt`, set the model path, and restart its API service. The existing Docker images do not install this optional runtime automatically.

## API and behavior

Authenticated admin/operator clients can POST JSON `{"text":"నమస్కారం","language_code":"te-IN","voice":"padmavathi","delivery":"calm"}` to `/v1/tts/standard`. `voice` accepts `padmavathi` or `venkatesh`; omit it to preserve the configured default. Omitted `pace` uses the selected voice's preset, while an explicit value overrides it. `delivery` accepts `calm` or `natural` and defaults to `calm`; the existing mood controls can choose warm/empathetic delivery. The response is directly downloadable `audio/wav`, with `X-Standard-Voice`, `X-Voice-Mode: standard`, `X-Delivery-Profile`, actual duration and a model-version header. No recorded-profile ID is required, and the route does not save the result in a speaker's media library. The browser keeps its preview until replacement/navigation. This route retains API access checks and request bounds. `/v1/capabilities` reports both standard choices and their individual availability/defaults separately from cloning.

The Windows setup produced a non-silent 2.15-second, 22,050 Hz Telugu smoke WAV. A real request through the running studio proxy returned HTTP 200, `audio/wav`, `standard` mode and 135,212 bytes. This is operational evidence; pronunciation, naturalness and commercial release acceptance remain separate evaluation work. CPU generation uses the original checkpoint's sample rate rather than falsely reporting the cloning engine's 24 kHz rate.

## Attribution and software terms

Piper runtime is [GPL-3.0-or-later](https://github.com/OHF-Voice/piper1-gpl); source and package terms apply to redistribution. The [Padmavathi model card](https://huggingface.co/rhasspy/piper-voices/blob/7a6c333ec560f0e688371adc2fbb7bbe105028c6/te/te_IN/padmavathi/medium/MODEL_CARD) credits trainer [PravalX](https://github.com/PravalX) and the [AI4Bharat IndicVoices-R dataset](https://huggingface.co/datasets/ai4bharat/indicvoices_r), reported as CC-BY-4.0. Retain this attribution and the downloaded model card. The dataset license is not presented as independent legal clearance for every checkpoint or a commercial product release. See [Piper's own commercial-use notes](https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/COMMERCIAL_USE.md).

The [Venkatesh model card](https://huggingface.co/rhasspy/piper-voices/blob/7a6c333ec560f0e688371adc2fbb7bbe105028c6/te/te_IN/venkatesh/medium/MODEL_CARD) gives the same trainer and dataset attribution. Both checkpoints output mono 22,050 Hz audio.
