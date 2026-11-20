# Human-like multilingual speech: working changes and remaining requirements

**Completed local run:** `data/research24k/runs/local-scratch-v3` finished 1,000 optimizer steps in 541.92 seconds on CPU. Mean training loss over the first/last 50 steps was 2.2024/1.2312; final held-out flow loss was 1.0828. These are optimization measurements, not human voice-quality scores. The complete acoustic-model-to-neural-vocoder diagnostic also produced finite audio with a public Telugu reference and Kannada target text; intelligibility and identity remain unvalidated. Aggregate evidence is in `evaluations/quality-pilot-training.json` and `evaluations/neural-vocoder-check.json`.

The first scratch checkpoint could produce a diagnostic waveform but had not learned convincing speech. A tiny model trained for 500 steps on about six minutes of audio cannot establish native pronunciation, the user's identity, or expressive naturalness. The current work addresses waveform synthesis, data scale, training memory and mood-aware application behavior. Human-like cloning remains an unachieved goal.

## Changes that run locally

The public speech seed now contains 499 selected clips, 1,648.5 seconds (27.5 minutes), and 64 published corpus speaker groups. Speaker/text/audio separation retains 426 training, 31 validation and 32 test clips. Ten records are excluded. Telugu, Kannada, Malayalam and Tamil have training examples; Hindi still has none. The new recordings are prepared at 24 kHz from source archives, rather than upsampling the previous 16 kHz cache. Source licenses, indexes, manifests and runs stay together in ignored `data/research24k/`. The earlier research remains in `data/research/`.

The new `neural_vocoder_pilot.yaml` acoustic model starts with random weights and has 826,237 parameters. It learns the exact 24 kHz/100-band Slaney log-magnitude features required by the pinned [NVIDIA BigVGAN-v2](https://huggingface.co/nvidia/bigvgan_v2_24khz_100band_256x) generator. Legacy HTK power-mel checkpoints are rejected by that generator. The generator itself is **pretrained**, not our from-scratch model. Reusing a trained waveform generator is an effective way to remove one quality bottleneck without pretending that a short CPU run can learn both tasks. A real Telugu known-audio reconstruction check produced finite audio; it is separate from generated text or speaker cloning.

The training loader keeps a bounded feature cache, computes normalization statistics incrementally and samples languages and speaker groups with balanced probabilities in the new configuration. It no longer retains every waveform's spectrogram or concatenates the complete feature corpus in memory. Metadata still scales with corpus size. This is single-process/single-device training; distributed training and full-scale throughput are not implemented or profiled. Resume requires the same configuration and manifest. Fine-tuning cannot silently change the feature format or reorder language IDs.

## Why these datasets

- [Google OpenSLR](../research/DATASETS.md) supplies the current native, transcribed, multi-speaker training seed. Clean recordings and known transcripts are a better starting point than indiscriminately mixing ASR audio, restored speech and synthetic voices. CC-BY-SA attribution is retained, and weight distribution review remains open.
- [IndicVoices-R](https://huggingface.co/datasets/ai4bharat/indicvoices_r) is the preferred larger coverage candidate, after actual access and cleaning. Its derivative/original family needs shared split exclusions. Restoration can alter fine acoustic detail.
- [Rasa](https://huggingface.co/datasets/ai4bharat/Rasa) is the expressive speech candidate. Emotion/style annotations must be inspected, mapped and checked by native listeners before training emotional controls. It has not been imported, and its access agreement has not been accepted by the agent.
- [SYSPIN](https://vaani.iisc.ac.in/dataset/syspindataset) is a clean Hindi/other-language source candidate after its access requirements are satisfied. Hindi should not be declared supported by a checkpoint merely because a language embedding exists.
- [IndicSentiment](https://huggingface.co/datasets/ai4bharat/IndicSentiment) is a separate text-polarity evaluation candidate. Its translated product/service reviews are not emotional audio, and its public validation/test material is not a voice-training set. The reviewed card has no explicit license field; original terms need review before importing it. No dataset loader code is executed.

The catalogue now has 15 entries. It records which data is prepared versus merely catalogued; gated access and missing rights are not bypassed. A larger public seed is still far below a meaningful foundation-model corpus.

## Mood and sentiment in the app

Playground and Assistant offer Auto, Calm, Warm, Gentle/empathetic and Off/default. Auto classifies the supplied wording as positive, negative, neutral or uncertain using the existing local pinned Ollama model and a strict JSON schema. It does not translate the input, rewrite enrollment transcripts, infer emotion from a voice, or diagnose a person's feelings. A returned label is not calibrated confidence. Explicit user delivery overrides classification; mixed/unclear text or an unavailable model uses calm delivery. The local classification deadline is bounded by `SENTIMENT_TIMEOUT_SECONDS`.

Positive wording suggests warm delivery; negative wording suggests gentle delivery; neutral/uncertain wording suggests calm delivery. This is an editable policy, not a rule that negative sentences should sound sad. The assistant uses the incoming text's polarity to guide its response tone; it does not infer the user's mental state. Speech from the stock Telugu checkpoint changes pace, volume and sentence gaps. Pitch is not shifted to imitate a person. Cloned speech selects a matching approved reference style when available, falls back to neutral when necessary, and reports whether the requested reference style was actually selected. Neither route claims learned emotional synthesis.

`POST /v1/sentiment/analyze` returns the classification/status/suggested mood. Speech requests accept `mood`; standard WAV responses expose actual delivery and sentiment headers. Existing API callers default to mood Off for compatibility. The studio defaults to Auto. The live local model matched expected labels on ten simple authored examples across all five languages; this is a small smoke check, not a native-reviewed benchmark or an accuracy guarantee. Native judgments, negation, sarcasm, mixed sentiment and code switching still need evaluation.

## Reproduce the new pilot

```powershell
.\.tools\uv-bootstrap\bin\uv.exe pip install --python .venv/Scripts/python.exe torch==2.8.0 --index-url https://download.pytorch.org/whl/cpu
.\.tools\uv-bootstrap\bin\uv.exe pip install --python .venv/Scripts/python.exe -r research/requirements.txt
.\.venv\Scripts\python.exe scripts/setup_neural_vocoder.py
.\.venv\Scripts\python.exe scripts/prepare_research_data.py --output data/research24k --sample-rate 24000 --speakers-per-archive 8 --clips-per-speaker 8 --budget-mb-per-dataset 160 --max-seconds 6
.\.venv\Scripts\python.exe scripts/train_research_model.py --config research/configs/neural_vocoder_pilot.yaml --manifests data/research24k/manifests --output data/research24k/runs/my-new-pilot --steps 1000
```

Set `RESEARCH_ROOT=data/research24k` for Model lab to show this store. Start the installed local language-model server with `scripts/start.ps1 -WithOllama` when starting the workspace; avoid launching duplicate API/web processes. The neural-vocoder setup downloads a pinned generator and required source (about 450 MB), verifies the checkpoint SHA, retains its MIT license, and does not download discriminator/optimizer files. It does not create a cloud account or a bill. Diagnostic model sampling still requires `--allow-unvalidated` and is not substituted for a working voice in Playground.

## What prevents the requested human-like model today

The final app configuration gives sentiment and assistant requests the same bounded `OLLAMA_CONTEXT_TOKENS=4096` to avoid differing implicit memory settings. An earlier live assistant check under local load hit the sentiment deadline and correctly used calm fallback. The final live check classified the negative Telugu message and selected empathetic tone in both the assistant and standard speech, returning HTTP 200. This development machine is not a latency or availability benchmark.

The current run is a small acoustic pilot. It needs far more licensed native speech and enough distinct speakers, Hindi data, expressive audio with dependable labels, suitable GPU compute, scale/architecture comparisons and training convergence. An arbitrary language cannot acquire correct pronunciation from UTF-8 support alone. Language lists are configurable for new training, but every added language needs data, compatible checkpoint mapping and independent testing; the app currently exposes the original five languages.

Speaker identity, accent, pitch range and expressive prosody must be assessed separately. Forcing identical instantaneous frequencies or pauses across different languages can reduce naturalness. Evaluate timbre/identity with independent calibrated embeddings and native ABX listening; evaluate pitch contours, timing and naturalness with held-out material. Keep test speakers/text and derivative dataset families separate. All 20 cross-language directions, emotional appropriateness and human naturalness still need acceptance under `research/evaluation_protocol.yaml`. Text-sentiment success, a falling training loss and known-audio vocoder reconstruction cannot replace those tests. The local 4 GB GPU does not satisfy the selected larger multilingual comparison worker's runtime profile, and no remote GPU or paid training run has been provisioned.
