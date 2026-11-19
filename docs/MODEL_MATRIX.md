# Model feasibility and rights

Checked 19 November 2026. Local hardware: NVIDIA GeForce RTX 3050 laptop GPU, 4,096 MiB VRAM. No real voice benchmarks have run; no consented reference has been supplied. Docker engine is stopped.

- **IndicF5**: [model card](https://huggingface.co/ai4bharat/IndicF5), [source](https://github.com/AI4Bharat/IndicF5). Card reports MIT and gated access. API takes text, reference WAV, and exact reference transcript; documented sample rate 24 kHz. Full-utterance output; streaming and cross-language identity are unverified. Remote code and exact snapshot require review.
- **IndicConformer**: [source](https://github.com/AI4Bharat/IndicConformerASR), [checkpoint](https://huggingface.co/ai4bharat/indic-conformer-600m-multilingual). Source requires a specialized NeMo installation. Candidate pending an isolated worker and checkpoint-level rights review.
- **faster-whisper**: [official implementation](https://github.com/SYSTRAN/faster-whisper). Selected first executable ASR adapter because CPU int8 avoids mandatory GPU residency. Exact converted checkpoint is configured as a local pinned snapshot; quality across the five languages remains unvalidated.
- **LLM**: Ollama HTTP adapter with an explicit locally installed model tag; model digest must be recorded in benchmark results. Multilingual behavior is a candidate until native-speaker tests pass.
- **Silero / Librosa**: optional analysis dependencies. Missing models produce `unavailable`, never invented word timings or identity scores. RMS segmentation is clearly labeled as a fallback.

Run `python scripts/model_inventory.py` to resolve immutable candidate revisions. This fetches metadata only, not model weights or a license approval. Use `python scripts/benchmark.py --help` for the live API benchmark harness. Phase 0 remains **BLOCKED / evidence pending** for hi-IN, te-IN, ta-IN, kn-IN, ml-IN.
