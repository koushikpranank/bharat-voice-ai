/** Progressive phrase playback. Stop invalidates queued and decoding audio immediately. */
export class PhrasePlayer {
  private context: AudioContext | null = null;
  private sources = new Set<AudioBufferSourceNode>();
  private next = 0;
  private generation = 0;

  async ready() {
    this.context ??= new AudioContext();
    await this.context.resume();
  }

  async append(encoded: string) {
    const current = this.generation;
    const context = this.context;
    if (!context) throw new Error("Audio player is not ready");
    const raw = Uint8Array.from(atob(encoded), (char) => char.charCodeAt(0));
    const buffer = await context.decodeAudioData(raw.buffer);
    if (current !== this.generation) return;
    const source = context.createBufferSource();
    source.buffer = buffer;
    source.connect(context.destination);
    const start = Math.max(context.currentTime + 0.015, this.next);
    source.start(start);
    this.next = start + buffer.duration;
    this.sources.add(source);
    source.onended = () => this.sources.delete(source);
  }

  stop() {
    this.generation++;
    for (const source of this.sources) {
      try {
        source.stop();
      } catch {
        /* already finished */
      }
      source.disconnect();
    }
    this.sources.clear();
    this.next = 0;
  }

  close() {
    this.stop();
    void this.context?.close();
    this.context = null;
  }
}

export type PhraseEvent = {
  type: "start" | "text" | "audio" | "done" | "error";
  text?: string;
  delivery?: string;
  reply?: string;
  audio_base64?: string;
  code?: string;
};

export async function readPhrases(
  response: Response,
  onEvent: (event: PhraseEvent) => Promise<void>,
) {
  if (!response.ok) throw new Error("Voice service unavailable");
  const reader = response.body?.getReader();
  if (!reader) throw new Error("Audio streaming is unavailable");
  const decoder = new TextDecoder();
  let pending = "";
  let completed = false;
  try {
    while (true) {
      const { value, done } = await reader.read();
      pending += decoder.decode(value, { stream: !done });
      if (pending.length > 8 * 1024 * 1024)
        throw new Error("Audio phrase exceeds limit");
      let index: number;
      while ((index = pending.indexOf("\n")) >= 0) {
        const line = pending.slice(0, index);
        pending = pending.slice(index + 1);
        if (line.trim()) {
          const event: PhraseEvent = JSON.parse(line);
          await onEvent(event);
          completed ||= event.type === "done";
        }
      }
      if (done) break;
    }
    if (pending.trim()) {
      const event: PhraseEvent = JSON.parse(pending);
      await onEvent(event);
      completed ||= event.type === "done";
    }
    if (!completed) throw new Error("Voice stream ended before completion");
  } finally {
    await reader.cancel();
    reader.releaseLock();
  }
}
