import { useState } from "react";
import { Api, type Capabilities } from "./api";
import { type RunAction } from "./StudioFields";

export function WorkspaceSettings({
  role,
  capabilities,
  busy,
  run,
  refresh,
  api,
}: {
  role: string;
  capabilities: Capabilities | null;
  busy: boolean;
  run: RunAction;
  refresh: () => Promise<void>;
  api: Api;
}) {
  const [audit, setAudit] = useState<
    { id: string; action: string; timestamp: number }[]
  >([]);
  return (
    <div className="studio-grid">
      <section className="panel">
        <div className="section-title">
          <h2>Speech engines</h2>
          <button
            className="text-button"
            disabled={busy}
            onClick={() => void run(refresh)}
          >
            Refresh
          </button>
        </div>
        {[
          ["Speech recognition", capabilities?.stt.configured],
          ["Text assistant", capabilities?.llm.configured],
          ["Standard Telugu speech", capabilities?.standard_tts?.configured],
          ["Recorded voice cloning", capabilities?.tts.configured],
        ].map(([name, configured]) => (
          <div className="provider-row" key={String(name)}>
            <strong>{name}</strong>
            <span className={`badge ${configured ? "success" : ""}`}>
              {configured ? "Configured" : "Not connected"}
            </span>
          </div>
        ))}
        <p className="muted">
          Standard Telugu speech runs locally with Piper. Choose Standard Telugu
          voices and a speaking voice in Playground. Recorded voice generation
          uses a separate reference-voice model:{" "}
          {capabilities?.tts.backend || "not connected"}.
        </p>
        {capabilities?.standard_tts?.voices?.map((voice) => (
          <div key={voice.id}>
            <div className="provider-row">
              <strong>
                {voice.name} ·{" "}
                {voice.presentation === "female" ? "Female" : "Male"}
              </strong>
              <span className={`badge ${voice.configured ? "success" : ""}`}>
                {voice.configured ? "Installed" : "Not installed"}
              </span>
            </div>
            {!voice.configured && (
              <pre style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>
                {`.\\.venv\\Scripts\\python.exe scripts/setup_standard_voice.py --voice ${voice.id} --add-only --restart-api`}
              </pre>
            )}
          </div>
        ))}
        {!capabilities?.standard_tts?.configured && (
          <>
            <p className="muted">
              Install the standard voice once from the project folder, then
              restart the API and refresh this page:
            </p>
            <pre style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>
              .\.venv\Scripts\python.exe scripts/setup_standard_voice.py
              --restart-api
            </pre>
          </>
        )}
        <a
          className="text-link"
          href="https://github.com/koushikpranank/bharat-voice-ai/blob/main/docs/RUNBOOK.md"
          target="_blank"
          rel="noreferrer"
        >
          Open setup instructions
        </a>
      </section>
      {["admin", "reviewer"].includes(role) && (
        <details className="panel">
          <summary>Workspace activity</summary>
          <button
            className="text-button"
            disabled={busy}
            onClick={() =>
              void run(async () => setAudit(await api.request("/v1/audit")))
            }
          >
            Load recent activity
          </button>
          {audit.map((item) => (
            <div className="audit-row" key={item.id}>
              <strong>{item.action}</strong>
              <small>{new Date(item.timestamp * 1000).toLocaleString()}</small>
            </div>
          ))}
        </details>
      )}
    </div>
  );
}
