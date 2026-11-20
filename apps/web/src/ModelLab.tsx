import { useEffect, useState } from "react";
import { Api } from "./api";
import { AudioPreview } from "./Recorder";

type Lab = {
  datasets: {
    id: string;
    name: string;
    source: string;
    languages: string[];
    role: string;
    license: string;
    access: string;
    notes: string;
  }[];
  data: {
    language_counts: Record<string, number>;
    audio_seconds: number;
    speaker_groups: number;
    splits: Record<string, number>;
    untrained_target_languages: string[];
  } | null;
  runs: {
    id: string;
    name: string;
    initialization: string;
    parameter_count: number;
    steps_completed: number;
    status: string;
    last_train_loss: number;
    validation_flow_loss: number;
    untrained_languages: string[];
    feature_kind: string;
    sampling: string;
    gpu_name?: string;
    precision?: string;
    effective_batch_size?: number;
  }[];
  cross_language_pairs: { reference: string; output: string; status: string }[];
  scratch_deployment_ready: boolean;
  vocoder_check: { finite_audio: boolean; sample_rate: number } | null;
  artifact: {
    name: string;
    selected_checkpoint_step: number;
    training_steps_completed: number;
    parameters: number;
    asr_diagnostic_status?: string;
  } | null;
  preview: {
    target_text: string;
    target_language: string;
    reference_language: string;
    quality_status: string;
  } | null;
};

export function ModelLab({ api }: { api: Api }) {
  const [lab, setLab] = useState<Lab | null>(null),
    [error, setError] = useState(""),
    [audio, setAudio] = useState<Blob | null>(null),
    [previewBusy, setPreviewBusy] = useState(false);
  async function loadPreview() {
    setPreviewBusy(true);
    try {
      setAudio(await api.blob("/v1/research/preview"));
      setError("");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Preview unavailable");
    } finally {
      setPreviewBusy(false);
    }
  }
  async function refresh(signal?: AbortSignal) {
    try {
      const data = await api.request<Lab>(
        "/v1/research/status",
        "GET",
        undefined,
        signal,
      );
      if (!signal?.aborted) {
        setLab(data);
        setAudio(null);
        setError("");
      }
    } catch (e) {
      if (!signal?.aborted)
        setError(e instanceof Error ? e.message : "Model lab unavailable");
    }
  }
  useEffect(() => {
    const controller = new AbortController();
    void refresh(controller.signal);
    return () => controller.abort();
  }, [api]);
  return (
    <div className="studio-grid">
      <section className="panel">
        <div className="section-title">
          <h2>Our training model</h2>
          <button className="text-button" onClick={() => void refresh()}>
            Refresh
          </button>
        </div>
        {error && <p role="alert">{error}</p>}
        {!lab && !error && <p role="status">Loading training records…</p>}
        {lab && (
          <>
            <p className="notice">
              Research prototype. Human-like speech and cross-language voice
              identity have not passed evaluation.
            </p>
            {lab.runs.length ? (
              lab.runs.map((run) => (
                <article className="recording-item" key={run.id}>
                  <h3>{run.id}</h3>
                  <p>
                    {run.parameter_count.toLocaleString()} parameters ·{" "}
                    {run.steps_completed} completed steps ·{" "}
                    {run.initialization === "random"
                      ? "Started from random weights"
                      : "Fine-tuned from a local checkpoint"}
                  </p>
                  <p className="muted">
                    {run.status.replaceAll("_", " ")} ·{" "}
                    {run.feature_kind?.replaceAll("_", " ")}
                  </p>
                  {run.gpu_name && (
                    <p className="muted">
                      {run.gpu_name} · {run.precision} · Effective batch{" "}
                      {run.effective_batch_size}
                    </p>
                  )}
                  <p>
                    Training loss: {run.last_train_loss?.toFixed(3)} · Held-out
                    acoustic flow loss: {run.validation_flow_loss?.toFixed(3)}
                  </p>
                  <p className="muted">
                    These losses verify optimization. They are not naturalness
                    or voice-similarity scores.
                  </p>
                  {!!run.untrained_languages?.length && (
                    <p>
                      Missing training coverage:{" "}
                      {run.untrained_languages.join(", ")}
                    </p>
                  )}
                </article>
              ))
            ) : (
              <p>No training run has been recorded yet.</p>
            )}
            {lab.data && (
              <>
                <h3>Local speech data</h3>
                <p>
                  {Object.values(lab.data.language_counts).reduce(
                    (a, b) => a + b,
                    0,
                  )}{" "}
                  clips · {(lab.data.audio_seconds / 60).toFixed(1)} minutes ·{" "}
                  {lab.data.speaker_groups} corpus speaker groups
                </p>
                <p>
                  {Object.entries(lab.data.language_counts)
                    .map(([language, count]) => `${language}: ${count}`)
                    .join(" · ")}
                </p>
                <p className="muted">
                  Speaker groups and held-out text are separated before
                  training.
                </p>
              </>
            )}
            <h3>Cross-language acceptance</h3>
            {lab.artifact && (
              <article className="recording-item">
                <h3>Built model artifact</h3>
                <p>
                  {lab.artifact.name} ·{" "}
                  {lab.artifact.parameters.toLocaleString()} parameters
                </p>
                <p>
                  Selected checkpoint: {lab.artifact.selected_checkpoint_step}{" "}
                  steps. Training run: {lab.artifact.training_steps_completed}{" "}
                  steps.
                </p>
                <p className="muted">
                  Packaged research candidate. Human voice quality and identity
                  remain unvalidated.
                </p>
                {lab.artifact.asr_diagnostic_status ===
                  "requested_text_mismatch" && (
                  <p className="notice">
                    Speech checks found poor matching of the requested words.
                    This model is not ready for normal voice use.
                  </p>
                )}
              </article>
            )}
            {lab.preview && (
              <article className="recording-item">
                <h3>Listen to the trained model</h3>
                <p className="muted">
                  Public {lab.preview.reference_language} reference →{" "}
                  {lab.preview.target_language} target. This is experimental
                  model output; pronunciation and voice identity may be
                  inaccurate.
                </p>
                <p lang={lab.preview.target_language}>
                  {lab.preview.target_text}
                </p>
                <button
                  className="secondary"
                  disabled={previewBusy}
                  onClick={() => void loadPreview()}
                >
                  {previewBusy ? "Loading preview…" : "Load research preview"}
                </button>
                <AudioPreview blob={audio} />
              </article>
            )}
            {lab.vocoder_check?.finite_audio && (
              <p>
                Neural waveform synthesis checked at{" "}
                {lab.vocoder_check.sample_rate.toLocaleString()} Hz using known
                speech. This does not validate generated words or voice
                identity.
              </p>
            )}
            <p>
              {
                lab.cross_language_pairs.filter(
                  (pair) => pair.status === "passed",
                ).length
              }{" "}
              of {lab.cross_language_pairs.length} directed language pairs
              validated.
            </p>
            <p className="muted">
              Telugu → Kannada and Kannada → Telugu are separate tests. Every
              direction needs native listening and identity checks.
            </p>
            <h3>What still needs work</h3>
            <p className="muted">
              Large-scale training, Hindi coverage, expressive recordings,
              independent voice-identity evaluation and native-speaker listening
              remain required. Text sentiment guides delivery; learned emotional
              speech is not validated.
            </p>
          </>
        )}
      </section>
      <section className="panel">
        <h2>Dataset catalogue</h2>
        <p className="muted">
          All sources are indexed here. Downloaded subsets, original licenses
          and training files live together in the local research store.
        </p>
        {lab?.datasets.map((dataset) => (
          <details className="recording-item" key={dataset.id}>
            <summary>{dataset.name}</summary>
            <p>
              {dataset.languages.join(", ")} ·{" "}
              {dataset.role.replaceAll("_", " ")}
            </p>
            <p>
              {dataset.license} · {dataset.access.replaceAll("_", " ")}
            </p>
            <p className="muted">{dataset.notes}</p>
            {dataset.source.startsWith("https://") && (
              <a href={dataset.source} target="_blank" rel="noreferrer">
                Open original source
              </a>
            )}
          </details>
        ))}
      </section>
    </div>
  );
}
