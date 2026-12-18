# Reference-conditioned promotional voice

Current app location: **Voice Studio → Promotional Female — Natural Flow → Play Sample**. This promotional preset keeps emotions off. The main Studio now opens with the faster Bhavana call profile. Custom copies and API control are documented in the [speech platform runbook](SPEECH_PLATFORM.md). The new profile API regenerated the full 53.83-second approved script with exactly the same WAV bytes.

## Promotional Female — Natural Flow

This is also the workspace's default promotional female voice. The tenant-scoped `data/voice-presets/<tenant>/default-preset.txt` stores its preset identifier, separately from the immutable voice manifest. The catalog marks the default and the Telugu Playground reapplies its complete saved parameters whenever it opens, including after a browser/app restart. It waits for the saved settings before enabling generation, and reports an unavailable default speaker instead of silently generating with another voice. The default does not alter live conversational providers or other languages. Back up the pointer together with saved presets and encrypted media; no browser storage or new environment variable is required.

User approved this recording on 18 December 2026. It is saved in the app under **Playground → Saved neutral voices → Promotional Female — Natural Flow**. **Listen** plays the exact approved full recording; **Use** restores its speaker, generation seed, neutral delivery and tuning for new text. The private approval record and audio checksum are in `.local/promotion-reference/continuity-v3/user-approval.json`. Keep this preset and its encrypted media/speaker snapshot as the approved comparison baseline.

The follow-up investigation of reported breaks around 6–9 and 14 seconds found that most marked positions occur inside generated phrases, rather than at an external WAV join. In the Smooth Joins recording, the language-list phrase spans approximately 4.08–8.28 seconds and the next campaign phrase 8.28–15.37 seconds, including planned leading quiet. Boundary fades cannot repair pronunciation or discontinuous delivery generated inside those phrases.

**Promotional Female — Natural Flow**, preset `promotional-female-natural-flow-v3`, saves a fresh generation take with seed 2026. It retains the exact private female speaker tensors, model weights, original pitch controls, natural delivery, emotions off and the previous light EQ. The full campaign is regenerated, not spliced through voiced syllables. The frozen default seed remains 1729 for existing presets and calls. A selected take is passed through the dedicated worker's existing single inference lane; it bypasses greetings cached for the frozen seed and adds no model or inference pass. Existing saved manifests and recordings remain intact.

The local full preview lasts 53.83 seconds at mono 24 kHz, with peak 0.357 and zero clipped samples. On the same language-list text, the largest adjacent-sample difference falls from 0.554 to 0.115. Two measured internal quiet spans in the following campaign phrase change from 560/610 ms to 430/320 ms. These are signal diagnostics, not proof of naturalness: quiet spans at sentence punctuation can be appropriate, and large sample differences can include real consonants. No silence stripping, pitch flattening, denoising or word overlap is applied.

The English-only test sentence, “Please share your phone number. I will call you tomorrow.”, is recognized verbatim in both the frozen and selected takes using English-forced local Whisper. Telugu-forced and mixed-language recognition still shows spelling/phonetic errors; native listening is required to assess Telugu, code switching and the reported artifacts. Neither English recognition nor signal checks establish human likeness. The new recording and first-18-seconds comparison, timestamp diagnosis, four-seed probe and recognizer outputs are private under `.local/promotion-reference/continuity-v3/`. All 258 backend tests passed with one optional skip, including saved-take propagation, neutral speaker enforcement, seed validation, worker cache bypass and unchanged frozen defaults.

## Promotional Female — Smooth Joins

The revised comparison for reported breaks/clicks is **Promotional Female — Smooth Joins**, preset `promotional-female-smooth-joins-v2`. Promotional reading now groups adjacent short complete sentences within the existing 100-character inference budget. Punctuation stays in the text for model-generated phrasing, paragraphs remain separate, and incomplete continuation chunks are not merged. Conversational chunking is unchanged. For the campaign script, model calls fall from 18 to 13, removing five external phrase joins. Existing four-millisecond outer fades and quiet boundary handling are retained; voiced words are not crossfaded over each other.

The new full-script preview is regenerated with the same private speaker and seed. It uses +0.75 dB clarity, +0.5 dB body, +0.75 dB air and −1.5 dB output gain. Bass boost, compression, fillers, forced WPM and emotions stay off, with no pitch shift or model replacement. The local standard-API preview is 51.82 seconds / mono 24 kHz; its peak is 0.694 and it has zero clipped samples. All previous preset manifests and speaker bytes remain unchanged. Private reproduction files and reports are under `.local/promotion-reference/smooth-joins-v2/`.

Validation: 249 backend tests passed with one optional skip, including bounded grouping, retained punctuation/words, paragraph pauses, unchanged conversation splitting and neutral joins. A real stream check groups the three short campaign questions/statements into one phrase and retains a separate paragraph with zero-valued audio edges. Reduced joins and lower peaks do not establish that every audible artifact is resolved. Native listening remains required; no acoustic model training was performed.

## Promotional Female — Bright & Full

Select **Promotional Female — Bright & Full** in the saved voices panel for a modest lift from the saved Clear voice: +2 dB clarity, +1 dB body and +2 dB air, with bass and gain at zero. It keeps the same female speaker, original pitch and timing, natural delivery and emotions off. Compression, fillers and forced WPM remain off. The existing neutral presets are preserved.

Its full-script preview is derived from the archived original studio waveform, without regenerating speech or changing joins. The preview stays at 51.57 seconds / mono 24 kHz, has zero clipped samples and uses the same four-millisecond outer fades. Measured against the Clear preview, body-band energy rises 1.51 dB, clarity 0.98 dB and air 0.97 dB. These measurements establish the EQ change; perceived warmth and brightness still need listening review. Private audio, the reproduction script and the report are under `.local/promotion-reference/bright-full/`. The immutable preset identifier is `promotional-female-bright-full-v1`; its encrypted preview/speaker objects and manifest use the existing tenant-scoped storage.

## Latin hints for Telugu pronunciation

Select **Neutral Female — Saved Opening** under Saved neutral voices to keep its private female speaker, natural delivery, original tone/pace and emotions off. The pronunciation box now accepts the same `word = hint` syntax with native Telugu spelling or Latin hints:

```text
నమస్కారం = na-mas-KAA-ram
నీరు = nee-ru
కౌశిక్ = kou-shik
UPI = U P I
```

Use **Preview pronunciations** to see the resolved spelling, then generate speech. Generate also resolves the hints automatically. The first example resolves to `నమస్కారం`; only the Telugu spelling reaches the synthesis path. English source words keep English spellings, and other English words in the script are untouched.

Latin hints are matched against the source Telugu word's consonants and syllable structure. This retains the original retroflex/dental consonants, sibilants, aspirates, conjuncts and nasal spelling when the Latin spelling is underspecified. It is a bounded pronunciation adapter, not a general transliteration service: a hint such as `hello` for `నమస్కారం` is rejected. Use a native Telugu replacement for changing consonants, adding/removing syllables, or unsupported letter forms. For multiple Telugu words in one rule, separate the corresponding word hints with spaces and use hyphens inside each word. Use separate rules for Telugu and English words.

| Latin hint | Telugu vowel |
| --- | --- |
| `a`, `aa` | అ, ఆ |
| `i`, `ii` / `ee` | ఇ, ఈ |
| `u`, `uu` / `oo` | ఉ, ఊ |
| `ae` / `ei`, `ai` | ఏ, ఐ |
| `oe` / `oa`, `au` / `ou` | ఓ, ఔ |
| `e`, `o` | Preserve the source's short/long ఎ/ఏ or ఒ/ఓ where applicable |

Capital letters do not add stress, volume, pitch shifts or emotion processing. `KAA` and `kaa` both specify a long vowel. Latin hint hyphens establish token boundaries without inserting spoken pauses: `a-ai` and `aa-i` have distinct resolutions. Ambiguous unseparated grouping is rejected for correction. The Telugu glyph/vowel-sign tables follow the [Unicode Telugu chart](https://www.unicode.org/versions/Unicode17.0.0/core-spec/chapter-12/) and [Telugu character names](https://www.unicode.org/Public/18.0.0/charts/nameslist/0c00/); the original source word supplies consonant distinctions absent from casual Latin spelling.

The API accepts Latin hints directly in `POST /v1/tts/standard`. The text-only preview is `POST /v1/tts/pronunciations/preview` with `{"pronunciations": [{"word": "నమస్కారం", "say_as": "na-mas-KAA-ram"}]}`; it returns both the resolved Telugu `say_as` and original `phonetic_hint`. It runs without TTS inference and uses the same validation as generation.

Local verification: 247 backend tests passed (one optional skip), 37 frontend tests passed, and the web build, formatting and source lint passed. A real API render using the Saved Opening preset produced a 3.55-second Telugu/English sample with zero clipped samples. Native spelling and `na-mas-KAA-ram` generated byte-identical WAVs in that comparison. Speaker/rules checksums and all three saved-preset records stayed unchanged. Median input conversion was 0.0247 ms over 1,000 local runs (p95 0.0303 ms); this excludes synthesis and is not a cloud latency/concurrency claim. Private comparison audio and the report are under `.local/phonetic-hints/`.

For the saved neutral female voice, include `preset_id: "neutral-female-saved-opening-v1"`, `language_code: "te-IN"` and the script in the standard request. Its saved parameters enforce `mood: off`, `delivery: natural`, `tone: original` and `pace: 1`. Per-request pronunciation overrides remain separate from the immutable saved recording/configuration. The checksum-locked `services/standard_voice/pronunciation.py` and model/speaker assets are unchanged; the new adapter is `services/standard_voice/phonetic_hints.py`. Conversion uses ordinary bounded Python parsing with no new model, GPU or network dependency.

## Saved neutral voices

The Playground's **Saved neutral voices** panel provides the preserved recording and a separate **Neutral Female — Clear** option. **Listen** loads the lossless full-script preview into the player; **Use** applies that voice's frozen neutral settings to new text. Adjusting a tuning control leaves the frozen preset, while text and pronunciation corrections keep it selected. All tuning bars remain available. Neither option is an expressive delivery preset.

The clear preview uses the exact 51.57-second original studio waveform with only +1 dB clarity, −1 dB body and +1 dB air. No new model generation, pitch shift, WPM conversion, compression, gain, fillers or emotion processing is used to make this comparison. The original file remains byte-for-byte unchanged; both previews have zero clipped samples. Four-millisecond outer fades are reapplied after EQ. New text uses complete-clause reading and the existing phrase-edge fades; model-generated pronunciation and local pitch contours still need listening review.

Reproduce/save locally with `.venv/bin/python -m scripts.save_neutral_voices` after producing the clean-neutral studio sample. This command checks the recording's measured speaker hash against the current speaker, then archives immutable manifests under `data/voice-presets/<tenant>/` and encrypted preview/speaker objects through `MediaStore`. Original input/output and reports stay private under `.local/promotion-reference/`. Keep the media encryption key and these directories in backups. The manifests are local durable files; a cloud deployment must provision persistent storage before relying on them across restarts.

Authenticated endpoints: `GET /v1/tts/presets`, `GET /v1/tts/presets/{id}/audio`, and `POST /v1/tts/standard` with `preset_id`. Catalogs/previews are tenant scoped. Saved generation restores the saved neutral settings and rejects a changed/missing speaker with HTTP 409, leaving its archived preview available. The worker also rejects a reference file changed since its startup. Speaker snapshots do not load another model or consume an additional inference lane. Exact reference identity and perceived clarity are not established by checksum or clipping checks.

## Clean neutral delivery — emotions off

Choose **Promotional videos · clean neutral · emotions off** for the current correction to reported tearing at word/sentence joins. It uses the same private reference speaker with `mood: off`, `delivery: natural`, original pitch/pace and zero EQ, gain, compression, fillers or forced WPM. Playground and assistant mood controls now start with emotions off. Other explicitly selected expressive categories remain available.

Reading-mode phrase edges now use a **4 ms raised-cosine fade** into/out of silence. The fade keeps all samples and does not overlap adjacent spoken words. Tests verify zero-amplitude edges, unchanged voiced interiors and unchanged duration apart from the planned quiet gap. Conversation mode retains its previous boundary policy. This addresses a potential source of join clicks; it does not prove that every perceived tearing artifact has been removed.

Explicit Natural delivery bypasses emotion shaping entirely, including the transition from a previously emotional phrase. The streaming assistant maps an Off instruction to Natural delivery rather than a calm profile. The existing same-speaker reading plan and acronym rules still apply. No pitch correction or constant-F0 flattening is used; ordinary speech intonation remains.

```sh
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 .venv/bin/python -m scripts.render_reference_promotion --style clean_neutral --output .local/promotion-reference/clean-neutral
```

The native-pace full campaign render is **51.48 seconds**, with zero clipped samples and peak **0.766**. It records `emotion_processing: false` and `time_stretching: false`; all tuning fields are zero or unset. Use the lossless WAV for listening so MP3 encoding is excluded from the comparison. The previous active and sweet exports remain available privately. Validation: 204 Python tests passed (one optional skip), all 35 frontend tests, build, formatting and lint passed. Perceived smoothness and pronunciation still need a listening check.

A real standard-API render completed as **51.57 seconds**, with `emotion_status: off`, `delivery: natural` and zero clipped samples. A streamed Telugu/English join check confirmed zero first/last samples on both phrases, with no stream errors. The actual studio-rendered lossless file is `.local/promotion-reference/clean-neutral/clean-neutral-studio.wav` and the measurements are in `service-verification.json` beside it.

## Bright, active and sweet delivery

Choose **Delivery category → Promotional videos · bright, active & sweet** in the Playground. This uses the existing private reference speaker, one consistent Happy delivery profile and original pitch, with a 114 WPM target, −1 dB bass, −2 dB vocal body, +3 dB clarity, +3 dB air and 25% gentle compression. Added gain and fillers stay off. The previous Smooth & Sweet category remains available for comparison.

The new preset sends `"reading_mode":"promotional"` to `/v1/tts/standard`. The gateway forwards `"phrase_mode":"reading"` to the CPU worker. Direct `/v1/tts/realtime/stream` requests can use the latter field too. The reading planner keeps up to 95 characters of complete sentence context before the existing 100-character hard boundary, preserving whole words and identifiers. Minimum quiet boundaries vary with context: 200 ms after statements, 260 ms after questions/exclamations and 360 ms between paragraphs; a forced continuation uses 120 ms. Existing quiet audio counts toward these gaps. A final speaking-rate adjustment also scales the gaps. These are reading defaults, not telephony latency guarantees.

English AI/DND/API/UPI and Telugu ఏఐ/డీఎన్‌డీ are spaced into initials in their original scripts. Other English and Telugu words are retained. The delivery uses one speaker/profile/seed across every language span; no automatic mood classifier or pitch-shifting step is added. Natural pitch movement remains present. Acronym spacing is a pronunciation aid, not proof of a correct accent.

Reproduce the full supplied campaign locally:

```sh
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 .venv/bin/python -m scripts.render_reference_promotion --style active_sweet --output .local/promotion-reference/active-sweet
```

The current full export lasts **50.01 seconds**, with **zero clipped samples** in both WAV and decoded MP3. It rendered in **6.07 seconds wall / 5.84 seconds CPU**, excluding model startup. The API also generated real English and mixed Telugu–English checks with the selected reference speaker and no clipped samples; a direct streamed reading request retained the full 69-character price sentence and the paragraph boundary. Automated verification includes 200 Python tests (one optional skip), 35 frontend tests, build, lint and formatting. These checks do not establish perceived human naturalness, native Telugu pronunciation or exact reference identity.

Outputs and detailed pause/phrase plans remain private under `.local/promotion-reference/active-sweet/`. The original campaign text is saved alongside them; the metadata records which acronym spellings were sent to synthesis. No new inference process or model download is needed.

The supplied Jessica and va1 recordings were analyzed locally. Both are female Telugu promotional recordings with similar spectral balance; the prior Bhavana export was lower-pitched and much heavier below 700 Hz. The current **Promotion Reference v2** averages speaker vectors from twelve five-second passages across both supplied recordings, and uses the expressive va1 opening as its intact acoustic reference. It uses Hima's native reference-conditioning path. The earlier single-passage Jessica profile remains backed up privately. The original recordings, conditioning vectors and generated speech remain in ignored local storage.

This is an extracted speaker vector plus acoustic reference frames, not another EQ pass over Bhavana, a fine-tuned checkpoint, or an exact recreation of ElevenLabs. The Hima upstream documents this saved-profile path at <https://huggingface.co/Prahaladha/hima-tts-nano-te> and <https://huggingface.co/Prahaladha/hima-tts-nano-te-ONNX>.

## Use the voice

In the Playground select **Delivery category → Promotional videos · reference match**. It selects **Promotion Reference**, Happy delivery, 102 WPM, −1 dB bass, +6 dB air, no added gain/clarity/body/compression and no fillers. The existing sliders remain editable. The earlier Bhavana categories stay available. The reference category is disabled when the private profile has not been built.

The standard speech, progressive TTS and streamed assistant routes accept `"voice":"promotion_reference"`. No upload path or speaker-file path is accepted from a request. The worker validates the profile checksum, tensor shapes, finiteness, fixed relative path and the two base graph checksums. A missing profile is rejected rather than substituting another speaker. Custom graphs load on the first reference request and are excluded from startup greeting warming.

## Rebuild privately

One-time extraction runs in the isolated cloning environment on CPU. The live worker does not import PyTorch, SpeechBrain or the encoder. The public asset list pins the upstream code, codec, speaker encoder and base INT8 graphs by revision and SHA-256 in `configs/promotion-reference-assets.json`.

```sh
uv pip install --python .local/clone-venv/bin/python speechbrain==1.0.3 sentencepiece==0.2.1 imageio-ffmpeg==0.6.0
.local/clone-venv/bin/python -m scripts.build_promotion_reference /path/to/va1.mp3 --start 0 --seconds 5 --identity-reference /path/to/jessica.mp3 --download
```

Choose a clean, complete 3–10 second Telugu passage. The builder saves the reusable vector/reference tensors and private source provenance under `data/models/hima-bilingual/custom/`. Restart the local worker and API to expose it. The files are deliberately ignored by Git; publishing code does not publish the supplied voice. The selected acoustic passage emphasizes the Telugu promotional opening. The optional identity pool uses starts at 0, 6, 12, 18, 24 and 30 seconds in each recording. Only normalized speaker vectors are averaged; acoustic/phonetic latent sequences are kept intact. This cannot mathematically separate accent from speaker identity. Omit --identity-reference to retain the original single-passage extraction path.

To reproduce the complete campaign export in the main local tooling environment (with its existing ONNX runtime and `psutil==7.2.2` installed):

```sh
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 .venv/bin/python -m scripts.render_reference_promotion
```

The renderer speaks complete short phrases with the same saved profile throughout, joins paragraphs with breathing room, and applies the lighter reference preset once. It saves the native and mastered WAVs, MP3, exact input script and metrics under `.local/promotion-reference/final/`. It fails if generation fails; it does not label a truncated phrase as a complete result.

## Initial v1 evidence — 26 November 2026

The two reference recordings last 42.27 and 55.88 seconds. Their measured median voiced fundamental frequencies were approximately 258 and 268 Hz; the earlier promotional export measured 197 Hz. The new Jessica-conditioned opening measured 225 Hz. Its 180–700 Hz energy fraction was about 64%, compared with about 61% in Jessica and 82% in the earlier Bhavana export. These are text-dependent acoustic comparisons, not identity percentages or a human similarity verdict.

Both candidate voices spoke **“Please share your phone number. I will call you tomorrow.”** and an independent local Whisper decoder forced to English recovered the complete text exactly. The normal Telugu-forced STT endpoint produced misleading repetitions for those pure-English samples, so its output was excluded from the English assessment. The mastered English check is about 5.26 seconds / 114 WPM. This verifies that one test phrase is recognizable; it does not certify the accent, all mixed-language paragraphs or native pronunciation. English input stays in English letters and passes through the existing pronunciation rules; no reference transcript, slang phrase or Telugu transliteration is substituted for it.

The full eleven-paragraph user script rendered as **51.81 seconds at 110 WPM**, with **zero clipped samples**, peak **0.651**, **8.78 seconds wall time** and **8.04 seconds CPU time**, excluding model initialization. These are offline single-render measurements, not a concurrent-call capacity test. No pitch shift was applied. A native Telugu/English listening review remains necessary, especially for loanwords, brand names, acronyms and expression.

The reusable profile is **8,840 bytes**, but it is not the entire runtime. Custom synthesis also requires about **57.4 MiB of base INT8 graphs** in addition to the existing assets. In the measured main-tooling process RSS grew from **504 MiB before first reference generation to 893 MiB after the full render**; this includes both graph variants, decoder allocations and audio buffers and is not a steady-state worker or incremental per-call estimate. The default Docker build includes the validation code but does not bundle private profiles or extra base graphs. A production deployment needs explicit private asset provisioning and fresh memory/concurrency tests. No 20 MiB runtime claim is made.

Validation covers checksum/path/tensor rejection, lazy custom greeting behavior, selected-speaker streaming, existing voice regressions, frontend build and controls. Automated checks cannot establish an exact reference voice, removal of every accent feature, audience attention or human naturalness.

Validation: 193 Python tests passed with one optional skip. All 35 frontend tests, the web build, formatting, lint and whitespace checks passed. The five Srinivas reference recordings retained their sample lengths, with at most one PCM16 level difference. A real Playground request completed the full reference-voice script at 51.81 seconds / 110 WPM.

## Current v2 calibration

Seventeen extracted/pool profiles and eight additional seed takes were compared on the same opening sentence against the va1 opening. Selection used ECAPA cosine distance, pitch difference and spectral-band distance; the score is a heuristic and is not an identity probability or human listening result. The selected profile uses the pooled identity and va1's first five seconds, with the original seed 1729. The opening's median voiced pitch moved from about 225 Hz to 272 Hz; the reference opening measured about 284 Hz. Both finalists' pure-English check transcribed exactly with the English-forced local recognizer.

The full-script median voiced pitch before final EQ was about **258 Hz**, versus **268 Hz** for va1 and **236 Hz** for the earlier export. The final v2 read lasts **55.8757 seconds**, versus **55.8759 seconds** for va1, by using a **102 WPM** target. Similar total duration does not establish sentence-level or phoneme-level alignment. The revised 1 WPM slider step supports this setting accurately.

Twelve small bass/clarity/air combinations were compared on the same generated audio. The selected −1 dB bass / +6 dB air preset moved the final 3.8–9 kHz spectral energy share to about **2.96%**, versus **3.11%** in the reference. No pitch shifting, reference-waveform splicing, fillers or English-to-Telugu rewriting is applied. Integrated loudness is **−24.29 LUFS**, versus **−23.78 LUFS** for va1; peak contours and expressive inflections still differ. The final WAV has zero clipped samples. The result is a closer measured approximation, not an identical ElevenLabs rendering.

The new full export is under `.local/promotion-reference/calibration-v2/final/`; the earlier v1 export remains under `.local/promotion-reference/final/`. Reproduce v2 with `scripts.render_reference_promotion --output .local/promotion-reference/calibration-v2/final`. Local rendering took **6.13 seconds wall / 5.96 seconds CPU**, excluding startup; tooling RSS after the render was about **1,033 MiB**. These are single offline-render figures, not a concurrent service capacity promise. The v2 profile still occupies **8,840 bytes** and does not add another inference process or graph variant beyond the existing reference path.

The one-time experiments, reference audio, profile backups and detailed acoustic reports are private under `.local/promotion-reference/calibration-v2/`. Relevant reference/worker/tuning tests passed (29 tests), plus web build, formatting and lint. Native listening remains the acceptance check for similarity and pronunciation.
