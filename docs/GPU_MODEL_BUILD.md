# GPU model build and reusable artifact

**Built on 20 November 2026:** the 4,926,393-parameter model completed 5,000 CUDA optimizer steps in 1,427.58 seconds (23.8 minutes). The validation-selected checkpoint is step 5,000. The exported model is `data/models/bharat-flow-v4/model.pt`; its checksum and dependencies are recorded in `manifest.json`. The requested-text speech check failed, so this is a built research artifact, not a usable human-like clone.

## Measured speech result

The held-out original Telugu and Kannada recordings had ASR character-error rates of about 3.2% and 8.3%. Generated outputs had rates above 100% because the recognizer produced unrelated inserted text. A matched Telugu waveform reconstruction through BigVGAN retained the original 3.2% character-error rate. This paired check points to acoustic-generation/training as the immediate bottleneck; it does not establish universal vocoder quality. No native listening, identity or emotional-speech acceptance has passed. The app reports the requested-text mismatch explicitly and keeps the model out of the normal cloned-voice route.

The next quality stage needs a stronger, better-validated acoustic training setup, more suitable native/expressive data and independent evaluation. Merely packaging this checkpoint or changing pace cannot satisfy the original human-like requirement. Hindi remains untrained.

This build moves the acoustic model from a CPU mechanics check to a larger, locally profiled CUDA training run. It still produces a research candidate, not a certified human-like voice clone. Training and packaging are real operations; software checks, loss values and a finite WAV do not certify pronunciation, speaker identity or emotional naturalness.

## Architecture and decisions

The v4 acoustic network starts from random weights. It has 4,926,393 parameters in the prepared corpus configuration: four Transformer layers at width 192, shared text/language conditioning, a reference-audio encoder and predicted output duration. It uses the separately identified pretrained BigVGAN-v2 waveform generator. The existing local sentiment and delivery controls remain independent of the neural model's training.

The new frontend converts text to shared eSpeak pronunciation symbols through pinned Piper 1.8.0, then encodes those symbols as UTF-8 bytes. This shares sound representations across scripts. Stored transcripts and source-language recognition are unchanged. Five-language frontend smoke checks returned nonempty symbols and fewer bytes than the original scripts for the tested words. That is not native-speaker pronunciation validation. Previous raw-byte checkpoints retain their original frontend; v4 starts fresh because changing token meanings underneath an existing embedding would be invalid.

A coarse monotonic text-position hint helps connect frame positions to the text sequence; attention can learn nonuniform timing. During inference, timing uses predicted duration, not a target recording's length. Text-conditioning dropout and classifier-free text guidance increase the model's ability to use text conditioning. Separate same-speaker utterances and an auxiliary reference-consistency loss encourage reference use. This loss is not independent identity verification. Reference masking now occurs between convolution layers so padding cannot change a valid reference's embedding. Earlier checkpoints retain their legacy behavior.

## Data and compute

The public training store is `data/training-v4/`. It contains 2,304 selected 24 kHz clips, 8,002.08 seconds (2.2 hours), and 157 published corpus speaker groups across Telugu, Kannada, Malayalam and Tamil. Speaker/text/audio separation leaves 2,133 training-manifest rows, 64 validation rows and 52 test rows; 55 rows are excluded. One training row has no distinct same-speaker reference, so the actual loader uses 2,132 rows from 148 training groups. These filename groups are not verified cross-corpus real-world identities. Hindi remains untrained.

Acquisition overlaps at most four independent sources, with a separate 1 GB archive-transfer ceiling per dataset per invocation. Existing verified clips are reused. All recordings, indexes, attribution/license files, manifests and checkpoints stay local. The archive licenses remain CC-BY-SA-4.0; model-weight distribution review is pending. Gated expressive corpora have not been imported or accepted on the account holder's behalf.

The CUDA environment lives in `.local/gpu-venv/`, separate from the studio's `.venv/`. Official PyTorch 2.8.0/CUDA 12.6 supports the installed RTX 3050. The local profile confirmed bfloat16 execution. The worst-context synthetic profile reserved about 374 MiB and measured about 0.16 seconds per optimizer step; this is not a speech-quality test or a whole-run duration prediction. Real data loading and validation add overhead. The training configuration limits the process's GPU allocator to 55% of device memory. No paid compute is provisioned.

Training uses bfloat16 autocast, micro-batch 4 and two-step gradient accumulation (effective batch 8). Feature caching is bounded. Validation uses a fixed seed and eight batches, restoring training random states afterward. The checkpoint with the lowest measured validation flow loss is retained as `best-checkpoint.pt`; this is an optimization proxy, not the best human voice. Final and best checkpoints remain separate. Optimizer/scaler state, CPU/CUDA random states, exact configuration, source-file fingerprints and environment versions are retained for resumption.

## Run the build

From PowerShell in this project:

```powershell
.\scripts\setup_gpu_training.ps1
.\scripts\build_local_model.ps1 -ConnectStudio
```

The build script prepares missing public data, trains or resumes the configured run, exports the validation-selected model, generates held-out samples and runs independent local ASR diagnostics. It does not overwrite existing model weights. An active run is not launched again.

`-ConnectStudio` updates only the two research-view paths in the local environment and restarts the project API. It preserves credentials and normal synthesis settings. Omit the switch when building a model without connecting the studio.

A larger continuation needs a new artifact name:

```powershell
.\scripts\build_local_model.ps1 -Steps 10000 -ArtifactName bharat-flow-v4-10k -ConnectStudio
```

The current artifact target is `data/models/bharat-flow-v4/`. It contains `model.pt` without optimizer tensors, `config.json`, a checksum/provenance manifest and a model card. It still requires the installed pinned BigVGAN asset and text frontend. Raw data, checkpoints and packages are excluded from Git. A packaged artifact remains explicitly unvalidated even if local metadata is edited to claim otherwise.

Explicit checkpoint recovery, when no run is active:

```powershell
.\.local\gpu-venv\Scripts\python.exe scripts/train_research_model.py --config research/configs/laptop_gpu_v4.yaml --manifests data/training-v4/manifests --output data/training-v4/runs/gpu-v4 --steps 5000 --resume data/training-v4/runs/gpu-v4/checkpoint.pt
```

The CLI uses an exclusive run lock. Resume needs the same corpus, architecture and configuration, apart from the desired cumulative step count. Use the documented fine-tuning mode and a new run folder for a compatible new corpus. Changing the text frontend, feature format or language mapping is rejected rather than silently corrupting conditioning.

## Use and inspect the model

Refresh the studio's Model lab. It reads the live run, built artifact manifest and an already generated public-reference preview. Loading that preview does not start GPU inference or training. The preview endpoint is restricted to the research workspace's admin. Private recordings, model tensors and filesystem paths are not exposed by the status endpoint.

For a diagnostic using an authorized local recording:

```powershell
.\.local\gpu-venv\Scripts\python.exe scripts/infer_research_model.py --checkpoint data/models/bharat-flow-v4/model.pt --reference C:/path/to/reference.wav --text "ನಮಸ್ಕಾರ. ನೀವು ಹೇಗಿದ್ದೀರಿ?" --language kn-IN --device cuda --output .local/my-research-sample.wav --allow-unvalidated
```

This is an experimental inference command, not a guarantee that the words or identity will be correct. Hindi output is rejected by this checkpoint. The working stock Telugu voice remains available independently. No research checkpoint is silently substituted into the regular cloned-voice route.

The sample builder uses different reference and target utterances. Early checks use the validation split; final diagnostic text comes from the test split. Independent local Whisper transcription compares original recordings and generated speech against native text. CER uses NFC/casefold normalization, removes punctuation and excludes spaces; WER uses whitespace-separated words. Insertions can produce error rates above 100% and are not clipped. ASR can hallucinate or miss native spellings, so it cannot certify human voice quality. Neither the ASR metrics nor the model's speaker-classification head establish identity or emotional appropriateness.

All requested languages, cross-language identity and learned emotional speech still need suitable data and real evaluation. The full goal remains the evaluation protocol in `research/evaluation_protocol.yaml`; a completed build is not production acceptance.

Primary implementation reference: [official PyTorch 2.8 installation matrix](https://pytorch.org/get-started/previous-versions/). The phonemizer API was inspected in the installed pinned package; the waveform generator's source/revision is tracked in `research/source_pins.json`.
