# Speech data collection and purpose

The machine-readable catalogue is [datasets.yaml](datasets.yaml), with immutable Hugging Face revisions in [source_pins.json](source_pins.json). Downloaded subsets, source indexes and licenses, portable manifests, runs and checkpoints live together under ignored `data/research/`. The full upstream corpora have not all been downloaded.

## Main TTS sources

[Google's OpenSLR Telugu](https://www.openslr.org/66/), [Kannada](https://www.openslr.org/79/), [Malayalam](https://www.openslr.org/63/) and [Tamil](https://www.openslr.org/65/) corpora provide native, transcribed multi-speaker speech under CC-BY-SA-4.0. These are the public local seed sources. The downloader retains attribution/license files, verifies HTTP byte ranges, reads only selected ZIP members, bounds transfer size and records canonical PCM checksums. It does not download several gigabytes of complete archives just to obtain a few minutes.

[IndicVoices-R](https://huggingface.co/datasets/ai4bharat/indicvoices_r) is a larger restored speech source; [Rasa](https://huggingface.co/datasets/ai4bharat/Rasa) adds expressive annotations; [IndicVoices](https://huggingface.co/datasets/ai4bharat/IndicVoices) supplies spontaneous speech that requires TTS cleaning. They are one overlapping source family where applicable, not independent leakage-safe corpora. Public metadata reports CC-BY-4.0 and gated contact-sharing access. The account holder must accept the actual access terms; the project does not bypass them or relabel a mirror as permission. Individual restored waveforms can differ from their original fine acoustic detail.

[IISc SYSPIN/LIMMITS](https://vaani.iisc.ac.in/dataset/syspindataset) is a clean speech candidate for Hindi, Telugu and Kannada. Release-specific terms, speaker exclusions and overlapping LIMMITS releases must be tracked. [IndicTTS](https://www.iitm.ac.in/donlab/indictts/database) has its own original database agreement; a downstream model card is not sufficient to replace those terms. These sources can fill the Hindi training gap after access and import are resolved.

## Robustness and evaluation sources

[Kathbath](https://huggingface.co/datasets/ai4bharat/Kathbath) and [Common Voice](https://commonvoice.mozilla.org/en/datasets) are useful for accent/channel robustness; ASR suitability does not automatically mean clean TTS suitability. Pin the selected release and preserve source-specific terms and available speaker grouping. [FLEURS](https://huggingface.co/datasets/google/fleurs) is reserved for evaluation here. Its lack of verified speaker identity means it cannot establish cross-language identity preservation by itself. Noncommercial [RAVDESS](https://zenodo.org/records/1188976) is an optional English expressivity research comparison and is excluded from the default/commercial mix.

The permissioned bilingual evaluation entry is a direct recording collection. Same-person references across languages help test identity independently of language/accent. This is evaluation evidence to collect, not a claim that all foundation-model training must consist of parallel bilingual recordings. Existing public filename speaker groups are not verified real-world identities across corpora. The new IndicSentiment entry is separate text-evaluation material, not speech training data.

## Initial seed and limits (historical)

The current larger 24 kHz seed and dataset decisions are documented in [the human voice and mood update](../docs/HUMAN_VOICE_AND_MOOD.md). The counts below describe the first 16 kHz run only.

The initial seed contains 119 selected real utterances, approximately 6.4 minutes, across four languages and 24 corpus speaker groups. One record is excluded when separating duplicates/held-out text; the manifests contain 78 training, 20 validation and 20 test items. Hindi has no imported training examples. This is a pipeline-verification set, not enough data to learn human-like multilingual speech.

Target recordings remain complete with their complete transcripts: overlength examples are filtered, not cropped while retaining unrelated text. A reference is a different utterance from the same corpus speaker group. Speaker grouping precedes splitting; normalized text and identical PCM are kept out of conflicting splits. Production ingestion additionally needs verified global identity linkage and dataset-family overlap handling. Audio quality filters are basic signal checks, not proof of transcript correctness or native pronunciation.

Use `prepare_research_data.py` to obtain a bounded seed. For high-fidelity experiments use a separate output root, `--sample-rate 24000`, and a duration limit matching the training config. New 24 kHz examples are derived from their source archive, not an upsampled 16 kHz cache. Keep all recordings, per-speaker features and manifests private; commit only provenance metadata, code and non-personal aggregate evidence.
