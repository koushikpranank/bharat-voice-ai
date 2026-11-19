# Internal team studio

The default workflow is now `WORKFLOW_MODE=internal`. The studio has four sections: Voices, Playground, Assistant and Settings. Detailed consent forms, independent reviewer verification and the ten-trial activation quota are removed from this internal workflow.

## Use it
1. Open the studio. Your local workspace loads automatically; there is no credential form or Connect button.
2. In **Voices**, create a voice with a name and a single confirmation that it is your voice or the speaker authorized internal use. Existing draft profiles show the same one-time confirmation. No evidence textarea, consent version entry or reviewer credential is needed.
3. Record/upload a clear sample. **Transcript fills automatically** using the selected language. Check or edit the words, then click **Save voice**. The app saves the original, runs audio checks, and makes usable recordings available automatically. New recordings can be added without a separate deactivation step.
4. Open **Playground** to generate speech. For immediate Telugu audio, select **Standard Telugu voice**; this built-in voice needs no recording or IndicF5 worker. **My recorded voice** uses your enrolled reference and requires the cloning engine. **Assistant** offers text responses or a voice conversation. The selected language is shared across these views. See [standard voice setup](STANDARD_TELUGU_VOICE.md).

Export and deletion are under **Manage voice**. Audio analysis details, delivery options and workspace activity are expandable rather than always visible. Existing recordings and permission evidence are preserved; no user permissions were auto-confirmed during the update.

Recognition shows a progress message and a retry action if it fails. You can always correct or type the transcript manually. Switching voice/language or starting another recording cancels the old request, so late recognition cannot overwrite a different recording or your edits. Auto-transcription uses the existing local ASR service; it does not require the voice-generation worker.

Transcription uses the selected **spoken** language and keeps its original script without translation or an LLM rewrite. Select Telugu for Telugu speech. English words within regional speech are left as recognized. Under **Recording options → Words and names**, optionally supply correct spellings in the original script, then choose **Transcribe again** to reuse the current audio. These are recognition hints, not automatic substitutions. Always listen and correct the transcript before saving: ASR can still mishear names, accents, repetitions and mixed-language speech. See [transcription details](TRANSCRIPTION.md).

Select your physical input under **Microphone** (on the development laptop: **Microphone Array (Realtek(R) Audio)**). While recording, the input meter should move. Virtual devices such as Steam Streaming Microphone may record silence. If no input is detected, stop, choose another microphone, check that it is unmuted, and record again. The app does not send fully silent captures to recognition. A valid no-audio/no-speech result is reported with guidance, not an HTTP validation error.

## What “ready” means
Ready means the reference passed basic audio usability checks for internal testing. It does not imply a listener MOS score, identity verification, or commercial release approval. A same-language reference and working speech engine are still needed to synthesize speech. This machine's IndicF5 worker remains unconfigured until model access and hardware setup are completed.

## Still private
The browser sends same-origin requests to the local web server, which adds its configured API credential privately. The credential is never returned to browser JavaScript or placed in the static build. The web server is bound to loopback and rejects foreign hosts/origins and cross-site requests. Direct API clients still need bearer credentials. This is a local single-workspace experience; shared network hosting needs an appropriate access layer.

Authentication, tenant isolation, encrypted media, withdrawal/deletion, upload bounds and live permission checks remain. Internal confirmation is recorded as `internal-v1` with the confirming actor; it is not presented as independent reviewer verification. Revoked voices cannot be re-enabled by simply confirming again.

## Optional reviewed API workflow
`WORKFLOW_MODE=reviewed` preserves the original review and ten-trial gates for API integrations that need them. The simplified browser studio is designed for internal mode. Legacy records are not deleted when switching modes. Use a separate deployment for a reviewed workflow, and reassess release requirements before offering the product outside the internal team.
