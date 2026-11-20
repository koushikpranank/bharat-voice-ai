# Training a multilingual voice model

**Latest build:** see [the v4 CUDA model artifact and measured speech result](GPU_MODEL_BUILD.md). It completed 5,000 GPU steps and can be loaded for diagnostic inference, but its independent requested-text checks failed. This is a real model build, not human-like voice-quality acceptance.

**Current revision:** [the 24 kHz neural-vocoder pilot and mood-aware workflow](HUMAN_VOICE_AND_MOOD.md) supersede the initial 16 kHz/Griffin-Lim prototype described below. Older checkpoints remain reproducible with their legacy frontend. The new acoustic model still starts randomly; its compatible waveform generator uses pretrained NVIDIA weights. Neither checkpoint has passed human voice-quality acceptance.

The new research objective is reference-conditioned Telugu, Kannada, Malayalam, Hindi and Tamil speech, including a Telugu speaker's identity used with Kannada target text and the reverse direction. This extends the original guide's MVP scope. The original requirements are retained unchanged; the current user request authorizes this research extension.

## What is implemented and trained

`research/model.py` implements a new 400,545-parameter local acoustic prototype. Its learned weights start randomly. It uses UTF-8 text tokens, language embeddings, a reference-audio encoder, a duration predictor and a Transformer flow-matching decoder that predicts mel-spectrograms. References and targets are different utterances of the same published corpus speaker group. It supports all five scripts structurally; that is not the same as training coverage.

The real local run `data/research/runs/local-scratch-v2` completed 500 optimizer steps on 78 public speech training clips across Telugu, Kannada, Malayalam and Tamil. Hindi is explicitly untrained. A separate test exercised checkpoint fine-tuning, and resumption was also exercised. The checkpoint, optimizer, normalization statistics, configuration, manifest fingerprint, loss history and run status are retained locally. See the non-personal aggregate evidence in `evaluations/research-training-smoke.json`.

The prototype has not passed intelligibility, naturalness or speaker-identity acceptance. Its diagnostic waveform path uses classical Griffin-Lim phase reconstruction, not a trained high-fidelity neural vocoder. The acoustic model is trained from scratch; no pretrained foundation weights are hidden in that claim. Achieving the human-like target additionally needs much more data, a suitable trained waveform generator, model-scale experiments and listening evidence. A falling optimization loss is not a MOS or cloning score.

## Why this architecture and two separate model tracks

- Shared byte tokens preserve every script without out-of-vocabulary characters or an unvalidated language-specific G2P dependency. They can cost more tokens than phonemes. Compare a validated phoneme frontend during scaling rather than assume bytes are optimal for pronunciation.
- Reference conditioning supplies a variable speaker representation instead of replacing the person with a named stock voice. Speaker classification helps training; it is not an independent speaker verification metric. Language leakage and cross-language generalization still need testing.
- Flow matching avoids a hand-labelled phoneme alignment requirement for the first research implementation. The duration model predicts output length at inference, rather than receiving the target's ground-truth duration.
- The tiny CPU configuration tests mechanics within available resources. The separate 24 kHz pilot configuration increases capacity and fidelity, but requires new source-rate data and GPU profiling; it is not a proven scale recipe.
- A pretrained baseline is a separate comparison/inference track. [Maya2 Native](https://github.com/MayaResearch/maya2-native) documents reference-conditioned cross-language support for all requested languages, but its supported runtime needs Linux/CUDA and substantially more GPU memory than the laptop. It has not run here. Its worker is described in `services/maya_worker/README.md`.
- [CLF5-2](https://github.com/QingyuLiu0521/Cross-Lingual_F5-TTS_2) is useful method research, but its published output coverage is English/Chinese. Indic-Parler and Indic-Speak supply stock/style comparisons rather than arbitrary registered-person cloning. Volt-TTS is another preview candidate for future benchmarking. The catalogue does not claim an unmeasured model is universally best.

Training from random initialization is the ownership/research route. Adapting a proven multilingual baseline is generally the more efficient route to a useful early voice; it does not count as training that baseline from scratch. Both can be compared against the same held-out tests instead of conflating their origins or reported scores.

## Local commands

Install an appropriate PyTorch build. The verified laptop run used the official CPU wheel; CUDA builds belong in a separate suitable GPU environment.

```powershell
.\.tools\uv-bootstrap\bin\uv.exe pip install --python .venv/Scripts/python.exe torch==2.8.0 --index-url https://download.pytorch.org/whl/cpu
.\.tools\uv-bootstrap\bin\uv.exe pip install --python .venv/Scripts/python.exe -r research/requirements.txt
.\.venv\Scripts\python.exe scripts/prepare_research_data.py
.\.venv\Scripts\python.exe scripts/train_research_model.py --output data/research/runs/my-run
```

The downloader's default is a small subset with a 48 MB per-dataset archive-transfer budget, using ranges and caches. A server ignoring ranges is rejected instead of silently downloading a full archive. `--sample-rate 24000 --max-seconds 15 --output data/research24k` prepares a distinct higher-rate seed for `research/configs/scale_pilot.yaml`. Larger speaker/utterance selections and transfer budgets must be selected explicitly. For gated or additional Hindi sources, import licensed rows in the manifest schema only after actual source access is available; this version does not bypass or automate their account agreements.

Resume with the same corpus/speaker mapping and architecture; `--steps` is the desired cumulative total:

```powershell
.\.venv\Scripts\python.exe scripts/train_research_model.py --output data/research/runs/my-run --resume data/research/runs/my-run/checkpoint.pt --steps 1000
```

For adaptation to a new prepared corpus, use `--finetune path/to/checkpoint.pt` with a new output folder. Acoustic weights and normalization statistics are loaded; the speaker-classification head and optimizer are initialized for the new speaker mapping. Architecture dimensions must match. This is fine-tuning our local model, not a supplied recipe for fine-tuning the unrelated Maya model.

Diagnostic inference requires `--allow-unvalidated`; unsupported/untrained target languages are rejected. It can produce finite audio without establishing intelligible words or a recognizable identity. Diagnostic output is intentionally not exposed as the working standard voice or as a production clone.

## Scale and acceptance

The 4 GB GPU is insufficient for the documented Maya inference profile and is not evidence of enough capacity for large foundation training. No remote GPU, cloud account or paid training run has been provisioned. Profile the pilot's peak memory, frames/second and loss stability on an appropriate GPU before estimating a full-run budget; those measurements, dataset hours and desired model capacity determine cost. Tens of gigabytes of free laptop storage are not enough to assume all large corpora can be downloaded and processed safely.

Use `research/evaluation_protocol.yaml`: speaker/text/audio/dataset-family separation; all 20 directed cross-language pairs; native pronunciation and intelligibility; independent identity similarity calibrated by language pair; blinded native-speaker naturalness ratings; prosody and actual latency/resource measurements. The initial targets remain MOS ≥4.3 and controlled human word accuracy ≥98%, not achieved results. Held-out bilingual recordings help distinguish speaker identity from accent and content. Emotional appropriateness requires suitable wording and listening judgments, not inference of a person's emotional state from pitch.

Software tests check data boundaries, gradient flow, optimizer updates and API contracts. They never promote a checkpoint based on synthetic fixtures or a manually edited ready flag. No cross-language pair has passed real voice-quality acceptance yet.
