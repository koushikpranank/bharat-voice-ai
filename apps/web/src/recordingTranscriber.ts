import type { Api } from "./api";

export type TranscriptionStatus = "idle" | "transcribing" | "ready" | "error";

export class RecordingTranscriber {
  private revision = 0;
  private controller: AbortController | null = null;

  constructor(
    private api: Pick<Api, "request">,
    private view: {
      text: (value: string) => void;
      status: (value: TranscriptionStatus) => void;
      error: (value: string) => void;
    },
  ) {}

  cancel() {
    this.revision++;
    this.controller?.abort();
    this.controller = null;
  }

  async transcribe(audio: Blob, language: string) {
    this.cancel();
    const revision = this.revision,
      controller = new AbortController();
    this.controller = controller;
    this.view.text("");
    this.view.error("");
    this.view.status("transcribing");
    const form = new FormData();
    form.append("file", audio, "recording");
    form.append("language_code", language);
    try {
      const result = await this.api.request<{ text: string }>(
        "/v1/stt/transcribe",
        "POST",
        form,
        controller.signal,
      );
      if (revision !== this.revision || controller.signal.aborted) return;
      if (typeof result.text !== "string" || !result.text.trim())
        throw new Error("No speech was recognized. Try a clearer recording.");
      this.view.text(result.text.trim());
      this.view.status("ready");
    } catch (error) {
      if (revision !== this.revision || controller.signal.aborted) return;
      this.view.error(
        error instanceof Error
          ? error.message
          : "Automatic transcription failed.",
      );
      this.view.status("error");
    } finally {
      if (revision === this.revision) this.controller = null;
    }
  }
}
