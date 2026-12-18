export type Language = {
  language_code: string;
  name: string;
  native: string;
  readiness: string;
};
export type RecordingAsset = {
  id: string;
  language_code: string;
  style: string;
  transcript: string;
  transcript_verified: boolean;
  duration_ms: number;
  qc_status: string;
  features: Record<string, unknown>;
};
export type Voice = {
  id: string;
  name: string;
  speaker_id: string;
  status: string;
  consent: { status: string };
  supported_reference_languages: string[];
  recordings: RecordingAsset[];
};
export type Trial = {
  id: string;
  language_code: string;
  media_id: string;
  text: string | null;
  naturalness: number | null;
  identity_approved: boolean;
  pronunciation_approved: boolean;
  reviewer: string | null;
};
export type Generation = {
  audio_url: string;
  media_id: string;
  language_code: string;
  model_version: string;
  timings_ms: Record<string, number>;
  mood?: MoodResult;
};
export type MoodResult = {
  sentiment: string;
  emotion?: string;
  sentence_delivery?: string;
  status: string;
  selected_mood: string;
  delivery_applied?: boolean;
};
export type Capabilities = {
  workflow_mode: "internal" | "reviewed";
  stt: { configured: boolean; backend: string };
  llm: { configured: boolean; model: string };
  tts: {
    configured: boolean;
    experimental_cross_language?: boolean;
    backend?: string;
    languages?: string[];
  };
  standard_tts?: {
    progressive?: boolean;
    configured: boolean;
    languages: string[];
    label: string;
    voice_cloning: false;
    default_voice?: string | null;
    voices?: {
      id: string;
      label: string;
      name: string;
      presentation: "male" | "female";
      description: string;
      configured: boolean;
      default_pace: number;
      default_tone: string;
    }[];
  };
};

async function responseError(response: Response, fallback: string) {
  try {
    const value = await response.json();
    if (typeof value.detail === "string" && value.detail.trim())
      return value.detail;
    if (Array.isArray(value.detail)) {
      const messages = value.detail.flatMap((issue: unknown) => {
        if (!issue || typeof issue !== "object") return [];
        const { msg, loc } = issue as { msg?: unknown; loc?: unknown };
        if (typeof msg !== "string" || !msg.trim()) return [];
        const path = Array.isArray(loc) ? loc : [];
        const field =
          path[0] === "body" || path[0] === "query" || path[0] === "path"
            ? path.slice(1)
            : path;
        const label =
          field[0] === "pronunciations" && typeof field[1] === "number"
            ? `Pronunciation rule ${field[1] + 1}`
            : field
                .filter(
                  (part) =>
                    typeof part === "string" || typeof part === "number",
                )
                .join(" · ");
        const message = msg.replace(/^Value error,\s*/i, "");
        return [label ? `${label}: ${message}` : message];
      });
      if (messages.length) return messages.join("\n");
    }
  } catch {}
  return fallback;
}

export class Api {
  constructor(public token: string = "") {}
  async request<T>(
    path: string,
    method = "GET",
    body?: unknown,
    signal?: AbortSignal,
  ): Promise<T> {
    const form = body instanceof FormData;
    const response = await fetch(path, {
      method,
      signal,
      headers: {
        ...(this.token ? { Authorization: `Bearer ${this.token}` } : {}),
        ...(!form && body ? { "Content-Type": "application/json" } : {}),
      },
      body: body ? (form ? body : JSON.stringify(body)) : undefined,
    });
    if (!response.ok) {
      throw new Error(await responseError(response, "Request failed"));
    }
    if (response.status === 204) return undefined as T;
    return response.json();
  }
  async blob(
    path: string,
    method = "GET",
    body?: unknown,
    onHeaders?: (headers: Headers) => void,
    signal?: AbortSignal,
  ) {
    const response = await fetch(path, {
      method,
      signal,
      headers: {
        ...(this.token ? { Authorization: `Bearer ${this.token}` } : {}),
        ...(body ? { "Content-Type": "application/json" } : {}),
      },
      body: body ? JSON.stringify(body) : undefined,
    });
    if (!response.ok)
      throw new Error(
        await responseError(
          response,
          "Audio or export unavailable. Check current consent and expiry.",
        ),
      );
    onHeaders?.(response.headers);
    return response.blob();
  }
}
