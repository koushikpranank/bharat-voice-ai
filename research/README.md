# Bharat multilingual voice research

The current 24 kHz pilot uses the matching pretrained BigVGAN-v2 waveform generator and a bounded feature cache. Prepared data and runs live in `data/research24k/`; the original 16 kHz experiments remain in `data/research/`. See [human voice quality and mood controls](../docs/HUMAN_VOICE_AND_MOOD.md) for the current workflow and remaining gaps.

This workspace separates a newly initialized, trainable research model from pretrained comparison workers and the existing standard voice. The current goal is reference-conditioned Telugu, Kannada, Malayalam, Hindi and Tamil speech, including cross-language speaker transfer. Target-language text is supplied explicitly; enrollment transcripts are not translated.

`datasets.yaml` is the central source catalogue. Downloaded indexes, licenses, selected real audio, manifests, training runs and checkpoints live under ignored `data/research/`. Public availability, access approval, training suitability and demonstrated cross-language quality are separate fields. The catalogue is curated, not a claim to list every speech dataset in existence.

The small local run proves data preparation, optimization, checkpointing and inference mechanics. It does not establish intelligible, human-like or identity-preserving speech. Promotion requires held-out speakers, text separation, all directed language pairs, native-speaker ratings and independent speaker-similarity evaluation.
