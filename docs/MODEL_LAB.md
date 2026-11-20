# Model lab and cross-language integration

The latest [GPU build](GPU_MODEL_BUILD.md) provides a reusable model artifact, live CUDA training metadata and a protected preview of actual generated research audio. The current artifact has not passed requested-text recognition checks; Model lab displays that finding explicitly. The preview uses public corpus references and does not validate the user's voice identity.

Refresh the local studio and open **Model lab**. It shows the central 15-source catalogue, prepared data counts, actual scratch-training runs, missing language coverage and the 20 directed cross-language acceptance cases. The current [24 kHz pilot and mood workflow](HUMAN_VOICE_AND_MOOD.md) add a real neural-vocoder check and a larger public seed. The trained local prototype is explicitly not deployment-ready. Training losses are optimization measurements, not naturalness or speaker-similarity scores.

The view is read-only. Training and corpus preparation run through the documented CLI, so clicking a page cannot start a large GPU bill or download a corpus. The API endpoint `/v1/research/status` is restricted to the admin of `RESEARCH_TENANT_ID`; it does not expose private manifest paths, audio or checkpoint tensors to another tenant. Root `RESEARCH_ROOT` defaults to `data/research`.

For your own voice, retain the exact reference recording and its confirmed transcript in the existing authorized profile. An already active profile can be reused; it is not necessary to create another profile per output language. The current local stock voice remains a separate feature, and enrollment does not itself fine-tune a neural model.

## Cross-language request contract

Output and reference languages are explicit. An example request has Kannada target text, `language_code=kn-IN`, `reference_language=te-IN`, the enrolled profile ID, and `experimental_cross_language=true`. Target-language text is supplied directly. Enrollment transcripts are not translated or rewritten.

The main API additionally requires `ENABLE_EXPERIMENTAL_CROSS_LANGUAGE=true` and `TTS_WORKER_BACKEND=maya2_native`, with a configured private worker. Without this compatible research configuration, the API retains same-language reference behavior. The optional selector appears in Playground's **My recorded voice** mode only when the experimental capability is configured. It never silently replaces an unavailable clone with a stock voice.

The prepared [GPU worker](../services/maya_worker/README.md) uses the pinned pretrained Maya2 Native model. That is a comparison/inference baseline, not our scratch checkpoint. It has not been installed or measured on an appropriate GPU in this session. The laptop has a 4 GB GPU and cannot meet the documented memory profile. No remote GPU or paid service has been created.

The API contracts are covered for all 20 ordered pairs across Telugu, Kannada, Malayalam, Hindi and Tamil. Those tests inject an explicitly named test provider to verify routing and metadata. They do not prove real voice identity or language quality; Model lab continues to report zero validated directions. A request alone, a metadata ready flag or a successful test tone cannot promote the scratch checkpoint.

## Next work needed for the human-like target

1. Obtain the account holder's actual access to the chosen larger TTS sources and prepare Hindi data. Review source-specific terms and retain provenance/attribution. The remaining sources are catalogued, not falsely reported as downloaded.
2. Select a private GPU host and storage budget. First profile a small training configuration and the pretrained baseline. Use measured throughput/memory and data hours to decide the full-run cost; no unmeasured price or time guarantee is supplied.
3. Train at meaningful scale and replace the diagnostic phase-reconstruction baseline with a suitable high-fidelity waveform generator. Compare from-scratch training with adaptation of proven models using the same held-out material.
4. Collect independent speaker and native-language judgments for every direction, including reverse directions, code switching, names, questions and calm conversational turns. Use `research/evaluation_protocol.yaml`; do not use the model's own speaker head as its independent identity judge.

The current deliverable is the implemented and locally exercised research/training foundation, plus the compatible app integration. Human-like, identity-preserving speech across all requested languages remains an unachieved acceptance goal.
