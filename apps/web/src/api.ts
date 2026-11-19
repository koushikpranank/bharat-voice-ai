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
};
export class Api {
  constructor(public token: string) {}
  async request<T>(path: string, method = "GET", body?: unknown): Promise<T> {
    const form = body instanceof FormData;
    const response = await fetch(path, {
      method,
      headers: {
        Authorization: `Bearer ${this.token}`,
        ...(!form && body ? { "Content-Type": "application/json" } : {}),
      },
      body: body ? (form ? body : JSON.stringify(body)) : undefined,
    });
    if (!response.ok) {
      let detail = "Request failed";
      try {
        const value = await response.json();
        detail =
          typeof value.detail === "string"
            ? value.detail
            : JSON.stringify(value.detail);
      } catch {}
      throw new Error(detail);
    }
    return response.json();
  }
  async blob(path: string) {
    const response = await fetch(path, {
      headers: { Authorization: `Bearer ${this.token}` },
    });
    if (!response.ok)
      throw new Error(
        "Audio or export unavailable. Check current consent and expiry.",
      );
    return response.blob();
  }
}
