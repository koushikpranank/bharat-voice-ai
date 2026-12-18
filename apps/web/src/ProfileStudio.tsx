import { useEffect, useRef, useState, type ComponentProps } from "react";
import { AudioPreview } from "./Recorder";
import { SpeechPlayground } from "./SpeechPlayground";
import { downloadBlob } from "./StudioFields";
import { pcmWave } from "./profileAudio";
import "./profiles.css";

type Profile = {
  id: string;
  name: string;
  display_name: string;
  is_custom: boolean;
  is_default: boolean;
  available: boolean;
  sample_ready: boolean;
  call_demo_seconds: number | null;
  locale: string;
  engine: string;
  model_version: string;
  use_case: string;
  sample_audio_url: string;
  version: number;
  prosody: { pitch: number; pace: number; volume: number };
  pacing: {
    pause_ms: number | null;
    sentence_gap_ms: number | null;
    breath_fillers: number;
  };
  style: {
    tone: string;
    warmth: number;
    emphasis: number;
    brightness: number;
    compression: number;
  };
  audio: { sample_rate: number; output_format: string };
  pronunciation_rules: { word: string; say_as: string }[];
  vocabulary_overrides: Record<string, string>;
};

type Suggestion = {
  id: string;
  status: string;
  kind: string;
  base_version: number;
  patch: object;
  evidence: { live?: string; whisper?: string; confidence?: string };
};

function rules(text: string) {
  return text
    .split(/\r?\n/)
    .filter((line) => line.trim())
    .map((line) => {
      const [word, say_as, extra] = line
        .split("=")
        .map((value) => value.trim());
      if (!word || !say_as || extra !== undefined)
        throw new Error("Use one word = pronunciation per line.");
      return { word, say_as };
    });
}

function Slider({
  label,
  value,
  min,
  max,
  step = 1,
  unit = "",
  onChange,
}: {
  label: string;
  value: number;
  min: number;
  max: number;
  step?: number;
  unit?: string;
  onChange: (value: number) => void;
}) {
  return (
    <label className="profile-slider">
      <span>
        {label}
        <output>
          {value}
          {unit}
        </output>
      </span>
      <input
        type="range"
        aria-label={label}
        min={min}
        max={max}
        step={step}
        value={value}
        onChange={(event) => onChange(Number(event.target.value))}
      />
    </label>
  );
}

export function ProfileStudio(props: ComponentProps<typeof SpeechPlayground>) {
  const { api, run, busy, role } = props;
  const [profiles, setProfiles] = useState<Profile[]>([]);
  const [draft, setDraft] = useState<Profile | null>(null);
  const [loading, setLoading] = useState(true);
  const [text, setText] = useState(
    "నమస్కారం! మీకు ఎలా సహాయం చేయగలను? Hello, how can I help you?",
  );
  const [pronunciations, setPronunciations] = useState("");
  const [vocabulary, setVocabulary] = useState("");
  const [audio, setAudio] = useState<Blob | null>(null);
  const [demo, setDemo] = useState<{ id: string; url: string } | null>(null);
  const [download, setDownload] = useState<Blob | null>(null);
  const [message, setMessage] = useState("");
  const [filter, setFilter] = useState("all");
  const [customName, setCustomName] = useState("");
  const [advanced, setAdvanced] = useState(false);
  const [learning, setLearning] = useState(false);
  const [suggestions, setSuggestions] = useState<Suggestion[]>([]);
  const [reviewState, setReviewState] = useState("pending");
  const [liveTranscript, setLiveTranscript] = useState("");
  const [whisperTranscript, setWhisperTranscript] = useState("");
  const [callDuration, setCallDuration] = useState(60);
  const [outcome, setOutcome] = useState("answered");
  const [callFile, setCallFile] = useState<File | null>(null);
  const [pendingDelete, setPendingDelete] = useState(false);
  const nameDialog = useRef<HTMLDialogElement>(null);
  const canEdit = ["admin", "operator"].includes(role);
  const canReview = ["admin", "reviewer"].includes(role);
  const phonePreview =
    draft?.style.tone === "sweet_call" &&
    draft.audio.sample_rate === 8000 &&
    draft.audio.output_format === "wav";

  useEffect(() => {
    return () => {
      if (demo) URL.revokeObjectURL(demo.url);
    };
  }, [demo]);

  function select(profile: Profile) {
    setDemo(null);
    setDraft(profile);
    setPronunciations(
      profile.pronunciation_rules
        .map((rule) => `${rule.word} = ${rule.say_as}`)
        .join("\n"),
    );
    setVocabulary(
      Object.entries(profile.vocabulary_overrides)
        .map(([word, value]) => `${word} = ${value}`)
        .join("\n"),
    );
    setAudio(null);
    setDownload(null);
    setPendingDelete(false);
  }

  async function reload(identity?: string) {
    const items = await api.request<Profile[]>("/v1/profiles");
    setProfiles(items);
    if (identity) {
      const next = items.find((item) => item.id === identity);
      if (next) select(next);
    }
    return items;
  }

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    api
      .request<Profile[]>("/v1/profiles", "GET", undefined, controller.signal)
      .then((items) => {
        if (controller.signal.aborted) return;
        setProfiles(items);
        const preferred =
          items.find((item) => item.is_default) ||
          items.find((item) => item.available);
        if (preferred) select(preferred);
      })
      .catch((error: Error) => {
        if (!controller.signal.aborted) setMessage(error.message);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [api]);

  function controls() {
    if (!draft) throw new Error("Choose a voice profile first.");
    return {
      prosody: draft.prosody,
      pacing: draft.pacing,
      style: draft.style,
      audio: draft.audio,
      pronunciation_rules: rules(pronunciations),
      vocabulary_overrides: Object.fromEntries(
        rules(vocabulary).map((rule) => [rule.word, rule.say_as]),
      ),
    };
  }

  async function preview() {
    if (!draft) return;
    setDemo(null);
    const result = await api.blob("/v1/tts/standard", "POST", {
      profile_id: draft.id,
      language_code: draft.locale,
      text,
      phone_preview: phonePreview,
      overrides: controls(),
    });
    setDownload(result);
    setAudio(
      draft.audio.output_format === "pcm_s16le"
        ? await pcmWave(result, draft.audio.sample_rate)
        : result,
    );
    setMessage(
      phonePreview
        ? "Phone preview ready · 8 kHz G.711 μ-law · Emotions off"
        : "Preview ready. Emotions are off.",
    );
  }

  async function save(asNew: boolean) {
    if (!draft) return;
    const saved = await api.request<Profile>(
      asNew ? "/v1/profiles" : `/v1/profiles/${draft.id}`,
      asNew ? "POST" : "PUT",
      {
        ...controls(),
        ...(asNew
          ? {
              source_profile_id: draft.id,
              name: customName.trim(),
              display_name: customName.trim(),
              use_case: draft.use_case,
            }
          : {
              expected_version: draft.version,
              display_name: draft.display_name,
              name: draft.name,
              use_case: draft.use_case,
            }),
      },
    );
    nameDialog.current?.close();
    setCustomName("");
    await reload(saved.id);
    setMessage(
      "Profile saved. Its new sample is queued in the background; refresh samples shortly.",
    );
  }

  async function refreshSuggestions(state = reviewState) {
    if (!draft) return;
    setSuggestions(
      await api.request<Suggestion[]>(
        `/v1/learning/suggestions?profile_id=${encodeURIComponent(draft.id)}&state=${state}`,
      ),
    );
  }

  async function review(suggestion: Suggestion, action: string) {
    if (!draft) return;
    const result = await api.request<{ profile: Profile; status: string }>(
      "/v1/learning/apply",
      "POST",
      {
        suggestion_id: suggestion.id,
        action,
        expected_version: draft.version,
      },
    );
    await reload(result.profile.id);
    setSuggestions([]);
    setMessage(
      action === "approve"
        ? "Reviewed version saved. The production default has not changed."
        : `Proposal ${result.status.replace("_", " ")}.`,
    );
  }

  async function ingest() {
    if (!draft) return;
    let encoded: string | undefined;
    if (callFile) {
      if (callFile.size > 14 * 1024 * 1024)
        throw new Error("Use call audio below 14 MB.");
      const bytes = new Uint8Array(await callFile.arrayBuffer());
      let binary = "";
      for (let i = 0; i < bytes.length; i += 32768)
        binary += String.fromCharCode(...bytes.subarray(i, i + 32768));
      encoded = btoa(binary);
    }
    await api.request("/v1/learning/ingest", "POST", {
      call_id: crypto.randomUUID(),
      profile_id: draft.id,
      profile_version: draft.version,
      call_duration: callDuration,
      outcome,
      live_transcript: liveTranscript,
      whisper_transcript: whisperTranscript,
      audio_base64: encoded,
    });
    setMessage(
      "Call queued for post-call analysis. Refresh proposals after processing.",
    );
  }

  if (loading)
    return (
      <section className="panel" role="status">
        Loading your saved voice profiles…
      </section>
    );
  return (
    <div className="profile-workspace">
      <aside className="panel profile-selector" aria-label="Voice profiles">
        <div className="profile-heading">
          <h2>Your voices</h2>
          <button
            type="button"
            disabled={busy}
            onClick={() =>
              void run(async () => {
                await reload();
              })
            }
          >
            Refresh samples
          </button>
        </div>
        <label>
          Use case
          <select
            value={filter}
            onChange={(event) => setFilter(event.target.value)}
          >
            <option value="all">All voices</option>
            <option value="promotional">Promotional</option>
            <option value="call_agent">Call agents</option>
            <option value="narration">Narration</option>
            <option value="general">General</option>
          </select>
        </label>
        <div className="profile-cards">
          {profiles
            .filter(
              (profile) => filter === "all" || profile.use_case === filter,
            )
            .map((profile) => (
              <article
                key={profile.id}
                className={`profile-card ${draft?.id === profile.id ? "active" : ""}`}
              >
                <button
                  className="profile-choice"
                  aria-pressed={draft?.id === profile.id}
                  disabled={busy}
                  onClick={() => select(profile)}
                >
                  <strong>{profile.display_name}</strong>
                  <span>
                    {profile.locale} · {profile.use_case.replace("_", " ")}
                    {profile.audio.sample_rate === 8000 && " · 8 kHz"}
                  </span>
                  <small>
                    {profile.is_default ? "Default · " : ""}
                    {profile.call_demo_seconds
                      ? `Saved call · ${profile.prosody.pace.toFixed(2)}×`
                      : `${profile.is_custom ? "Custom" : "Saved voice"} · v${profile.version}`}
                  </small>
                </button>
                {demo?.id === profile.id ? (
                  <audio
                    aria-label={`Saved call for ${profile.display_name}`}
                    autoPlay
                    controls
                    src={demo.url}
                  />
                ) : (
                  <button
                    type="button"
                    disabled={busy || !profile.sample_ready}
                    aria-label={`Play sample for ${profile.display_name}`}
                    onClick={() =>
                      void run(async () => {
                        const sample = await api.blob(profile.sample_audio_url);
                        if (profile.call_demo_seconds) {
                          setDemo({
                            id: profile.id,
                            url: URL.createObjectURL(sample),
                          });
                          setAudio(null);
                        } else {
                          setDemo(null);
                          setAudio(sample);
                        }
                        setDownload(null);
                      })
                    }
                  >
                    {profile.call_demo_seconds
                      ? `Play call · ${Math.round(profile.call_demo_seconds)} sec`
                      : profile.sample_ready
                        ? "Play Sample"
                        : "Preparing sample…"}
                  </button>
                )}
                {!profile.available && (
                  <p className="muted">Speaker unavailable</p>
                )}
              </article>
            ))}
        </div>
      </aside>
      <div className="profile-main">
        {message && (
          <p className="notice" role="status">
            {message}
          </p>
        )}
        {!draft ? (
          <section className="panel">
            No voice profiles are available. Open Advanced to configure a speech
            engine.
          </section>
        ) : (
          <>
            <section className="panel">
              <div className="profile-heading">
                <div>
                  <p className="profile-eyebrow">
                    {draft.use_case.replace("_", " ")} · {draft.locale}
                    {phonePreview && " · 8 kHz G.711 μ-law"}
                  </p>
                  <h2>{draft.display_name}</h2>
                </div>
                <span className="badge">Emotions off</span>
              </div>
              <label>
                Text to speak
                <textarea
                  rows={5}
                  value={text}
                  maxLength={1200}
                  onChange={(event) => setText(event.target.value)}
                />
              </label>
              <div className="profile-controls">
                <details>
                  <summary>Prosody &amp; Pitch</summary>
                  <Slider
                    label="Pitch"
                    value={draft.prosody.pitch}
                    min={-4}
                    max={4}
                    step={0.5}
                    unit=" st"
                    onChange={(value) =>
                      setDraft({
                        ...draft,
                        prosody: { ...draft.prosody, pitch: value },
                      })
                    }
                  />
                  <Slider
                    label="Speaking pace"
                    value={draft.prosody.pace}
                    min={0.8}
                    max={1.5}
                    step={0.05}
                    unit="×"
                    onChange={(value) =>
                      setDraft({
                        ...draft,
                        prosody: { ...draft.prosody, pace: value },
                      })
                    }
                  />
                  <Slider
                    label="Volume"
                    value={draft.prosody.volume}
                    min={-12}
                    max={6}
                    step={0.25}
                    unit=" dB"
                    onChange={(value) =>
                      setDraft({
                        ...draft,
                        prosody: { ...draft.prosody, volume: value },
                      })
                    }
                  />
                </details>
                <details>
                  <summary>Pacing &amp; Pauses</summary>
                  {(["pause_ms", "sentence_gap_ms"] as const).map((key) => (
                    <label key={key}>
                      {key === "pause_ms"
                        ? "Continuation pause"
                        : "Sentence gap"}
                      <select
                        value={draft.pacing[key] ?? "native"}
                        onChange={(event) =>
                          setDraft({
                            ...draft,
                            pacing: {
                              ...draft.pacing,
                              [key]:
                                event.target.value === "native"
                                  ? null
                                  : Number(event.target.value),
                            },
                          })
                        }
                      >
                        <option value="native">Native timing</option>
                        {[
                          60, 100, 120, 160, 180, 200, 250, 300, 360, 400, 500,
                        ].map((value) => (
                          <option key={value} value={value}>
                            {value} ms
                          </option>
                        ))}
                      </select>
                    </label>
                  ))}
                  <p className="muted">
                    These set minimum phrase gaps. Punctuation and the voice
                    keep natural pauses inside sentences.
                  </p>
                </details>
                <details>
                  <summary>Fillers &amp; Naturalness</summary>
                  <label>
                    Fillers
                    <select
                      value={draft.pacing.breath_fillers}
                      onChange={(event) =>
                        setDraft({
                          ...draft,
                          pacing: {
                            ...draft.pacing,
                            breath_fillers: Number(event.target.value),
                          },
                        })
                      }
                    >
                      <option value={0}>Off</option>
                      <option value={1}>Subtle</option>
                      <option value={2}>Occasional</option>
                    </select>
                  </label>
                  <label>
                    Tone
                    <select
                      value={draft.style.tone}
                      onChange={(event) =>
                        setDraft({
                          ...draft,
                          style: { ...draft.style, tone: event.target.value },
                        })
                      }
                    >
                      <option value="original">Original tone</option>
                      <option value="deep_clear">Clear and balanced</option>
                      <option value="sweet_call">
                        Sweet and clear · Calls
                      </option>
                    </select>
                  </label>
                  {(["warmth", "emphasis", "brightness"] as const).map(
                    (key) => (
                      <Slider
                        key={key}
                        label={key[0].toUpperCase() + key.slice(1)}
                        value={draft.style[key]}
                        min={-6}
                        max={6}
                        step={0.25}
                        unit=" dB"
                        onChange={(value) =>
                          setDraft({
                            ...draft,
                            style: { ...draft.style, [key]: value },
                          })
                        }
                      />
                    ),
                  )}
                  <Slider
                    label="Dynamic fullness"
                    value={draft.style.compression}
                    min={0}
                    max={100}
                    step={5}
                    unit="%"
                    onChange={(value) =>
                      setDraft({
                        ...draft,
                        style: { ...draft.style, compression: value },
                      })
                    }
                  />
                </details>
                <details>
                  <summary>Pronunciation &amp; Vocabulary</summary>
                  <label>
                    Pronunciation hints
                    <textarea
                      rows={3}
                      value={pronunciations}
                      placeholder="నమస్కారం = na-mas-KAA-ram"
                      onChange={(event) =>
                        setPronunciations(event.target.value)
                      }
                    />
                  </label>
                  <label>
                    Vocabulary overrides
                    <textarea
                      rows={3}
                      value={vocabulary}
                      placeholder="UPI = U P I"
                      onChange={(event) => setVocabulary(event.target.value)}
                    />
                  </label>
                  <p className="muted">
                    One word = spoken form per line. Telugu accepts native
                    spelling or Latin syllable hints. English words remain
                    English.
                  </p>
                </details>
                <details>
                  <summary>Output Format</summary>
                  <label>
                    Sample rate
                    <select
                      value={draft.audio.sample_rate}
                      onChange={(event) =>
                        setDraft({
                          ...draft,
                          audio: {
                            ...draft.audio,
                            sample_rate: Number(event.target.value),
                          },
                        })
                      }
                    >
                      <option value={24000}>24 kHz · Studio</option>
                      <option value={16000}>16 kHz</option>
                      <option value={8000}>8 kHz · Telephony</option>
                    </select>
                  </label>
                  <label>
                    Format
                    <select
                      value={draft.audio.output_format}
                      onChange={(event) =>
                        setDraft({
                          ...draft,
                          audio: {
                            ...draft.audio,
                            output_format: event.target.value,
                          },
                        })
                      }
                    >
                      <option value="wav">WAV · 16-bit mono</option>
                      <option value="pcm_s16le">
                        Raw PCM · signed 16-bit mono
                      </option>
                    </select>
                  </label>
                  <p className="muted">
                    Raw PCM previews play in a WAV wrapper; downloaded bytes
                    keep the selected format.
                  </p>
                </details>
              </div>
              <div className="button-row profile-actions">
                <button
                  className="primary"
                  disabled={
                    busy || !canEdit || !draft.available || !text.trim()
                  }
                  onClick={() => void run(preview)}
                >
                  Preview Text
                </button>
                <button
                  disabled={busy || !canEdit || !draft.is_custom}
                  onClick={() => void run(() => save(false))}
                >
                  Save Profile
                </button>
                <button
                  disabled={busy || !canEdit}
                  onClick={() => nameDialog.current?.showModal()}
                >
                  Save as New Profile
                </button>
                <button
                  disabled={busy}
                  onClick={() =>
                    select(
                      profiles.find((profile) => profile.id === draft.id) ||
                        draft,
                    )
                  }
                >
                  Reset to Default
                </button>
              </div>
              <div className="button-row">
                <button
                  disabled={
                    busy || !canEdit || draft.is_default || !draft.available
                  }
                  onClick={() =>
                    void run(async () => {
                      await api.request(
                        `/v1/profiles/${draft.id}/default`,
                        "PUT",
                      );
                      await reload(draft.id);
                      setMessage("Default saved for this workspace.");
                    })
                  }
                >
                  {draft.is_default
                    ? "Workspace default"
                    : "Make saved profile the default"}
                </button>
                {draft.is_custom && !draft.is_default && canEdit && (
                  <button
                    disabled={busy}
                    onClick={() => setPendingDelete(!pendingDelete)}
                  >
                    Delete custom profile
                  </button>
                )}
              </div>
              {pendingDelete && (
                <div className="notice">
                  <p>
                    Archive {draft.display_name}? Its version history will be
                    retained.
                  </p>
                  <button
                    disabled={busy}
                    onClick={() =>
                      void run(async () => {
                        await api.request(`/v1/profiles/${draft.id}`, "DELETE");
                        const items = await reload();
                        const next =
                          items.find((item) => item.is_default) || items[0];
                        if (next) select(next);
                      })
                    }
                  >
                    Archive profile
                  </button>
                  <button onClick={() => setPendingDelete(false)}>
                    Cancel
                  </button>
                </div>
              )}
            </section>
            <section className="panel">
              <h2>Listen</h2>
              <AudioPreview blob={audio} />
              {download && (
                <button
                  onClick={() =>
                    downloadBlob(
                      download,
                      `${draft.id}.${draft.audio.output_format === "wav" ? "wav" : "pcm"}`,
                    )
                  }
                >
                  Download audio
                </button>
              )}
            </section>
            <details
              className="panel"
              onToggle={(event) => setLearning(event.currentTarget.open)}
            >
              <summary>Call learning &amp; review</summary>
              {learning && (
                <>
                  <p>
                    Post-call analysis proposes changes for review. It never
                    replaces the live transcript or automatically changes the
                    default voice.
                  </p>
                  <details>
                    <summary>Ingest a completed call</summary>
                    <label>
                      Call audio (optional)
                      <input
                        type="file"
                        accept="audio/*"
                        onChange={(event) =>
                          setCallFile(event.target.files?.[0] || null)
                        }
                      />
                    </label>
                    <label>
                      Live transcript
                      <textarea
                        rows={3}
                        value={liveTranscript}
                        onChange={(event) =>
                          setLiveTranscript(event.target.value)
                        }
                      />
                    </label>
                    <label>
                      Faster Whisper transcript
                      <textarea
                        rows={3}
                        value={whisperTranscript}
                        onChange={(event) =>
                          setWhisperTranscript(event.target.value)
                        }
                      />
                    </label>
                    <label>
                      Call duration (seconds)
                      <input
                        type="number"
                        min={1}
                        max={7200}
                        value={callDuration}
                        onChange={(event) =>
                          setCallDuration(Number(event.target.value))
                        }
                      />
                    </label>
                    <label>
                      Outcome
                      <select
                        value={outcome}
                        onChange={(event) => setOutcome(event.target.value)}
                      >
                        {[
                          "answered",
                          "callback",
                          "opt_out",
                          "completed",
                          "no_answer",
                        ].map((value) => (
                          <option key={value} value={value}>
                            {value.replace("_", " ")}
                          </option>
                        ))}
                      </select>
                    </label>
                    <button
                      disabled={
                        busy ||
                        !canEdit ||
                        (!liveTranscript && !whisperTranscript && !callFile)
                      }
                      onClick={() => void run(ingest)}
                    >
                      Queue post-call analysis
                    </button>
                  </details>
                  <div className="button-row">
                    <label>
                      Proposals
                      <select
                        value={reviewState}
                        onChange={(event) => {
                          setReviewState(event.target.value);
                          void run(() =>
                            refreshSuggestions(event.target.value),
                          );
                        }}
                      >
                        <option value="pending">Pending</option>
                        <option value="approved">Approved</option>
                        <option value="rolled_back">Rolled back</option>
                        <option value="rejected">Rejected</option>
                      </select>
                    </label>
                    <button
                      disabled={busy}
                      onClick={() => void run(() => refreshSuggestions())}
                    >
                      Refresh proposals
                    </button>
                  </div>
                  {suggestions.length === 0 && (
                    <p className="muted">
                      No proposals loaded. Refresh after background processing.
                    </p>
                  )}
                  {suggestions.map((suggestion) => (
                    <article className="profile-proposal" key={suggestion.id}>
                      <strong>
                        {suggestion.kind} · {suggestion.status}
                      </strong>
                      {suggestion.evidence.live && (
                        <p>
                          {suggestion.evidence.live} →{" "}
                          {suggestion.evidence.whisper}
                        </p>
                      )}
                      {Object.entries(suggestion.patch).map(
                        ([category, values]) => (
                          <div key={category}>
                            <strong>{category.replaceAll("_", " ")}</strong>
                            <dl>
                              {Object.entries(
                                values as Record<string, unknown>,
                              ).map(([key, value]) => (
                                <div key={key}>
                                  <dt>{key.replaceAll("_", " ")}</dt>
                                  <dd>
                                    {value === null
                                      ? "Native timing"
                                      : String(value)}
                                  </dd>
                                </div>
                              ))}
                            </dl>
                          </div>
                        ),
                      )}
                      <p className="muted">
                        A transcript disagreement is unverified. Review names,
                        numbers and language before applying.
                      </p>
                      {canReview && suggestion.status === "pending" && (
                        <div className="button-row">
                          <button
                            disabled={
                              busy || Object.keys(suggestion.patch).length === 0
                            }
                            onClick={() =>
                              void run(() => review(suggestion, "approve"))
                            }
                          >
                            Approve new version
                          </button>
                          <button
                            disabled={busy}
                            onClick={() =>
                              void run(() => review(suggestion, "reject"))
                            }
                          >
                            Reject
                          </button>
                        </div>
                      )}
                      {canReview && suggestion.status === "approved" && (
                        <button
                          disabled={busy}
                          onClick={() =>
                            void run(() => review(suggestion, "rollback"))
                          }
                        >
                          Roll back this version
                        </button>
                      )}
                    </article>
                  ))}
                </>
              )}
            </details>
          </>
        )}
        <details
          className="panel"
          onToggle={(event) => setAdvanced(event.currentTarget.open)}
        >
          <summary>Advanced &amp; experimental</summary>
          {draft && (
            <p className="muted">
              {draft.engine} · Profile v{draft.version} · {draft.model_version}
            </p>
          )}
          {advanced && <SpeechPlayground {...props} />}
        </details>
      </div>
      <dialog ref={nameDialog}>
        <form
          onSubmit={(event) => {
            event.preventDefault();
            void run(() => save(true));
          }}
        >
          <h2>Save a new voice profile</h2>
          <label>
            Profile name
            <input
              autoFocus
              maxLength={100}
              value={customName}
              onChange={(event) => setCustomName(event.target.value)}
            />
          </label>
          <div className="button-row">
            <button className="primary" disabled={busy || !customName.trim()}>
              Save Profile
            </button>
            <button type="button" onClick={() => nameDialog.current?.close()}>
              Cancel
            </button>
          </div>
        </form>
      </dialog>
    </div>
  );
}
