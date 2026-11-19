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
          ["Voice generation", capabilities?.tts.configured],
        ].map(([name, configured]) => (
          <div className="provider-row" key={String(name)}>
            <strong>{name}</strong>
            <span className={`badge ${configured ? "success" : ""}`}>
              {configured ? "Configured" : "Not connected"}
            </span>
          </div>
        ))}
        <p className="muted">
          Voice generation needs an IndicF5 worker. Recognition and the text
          assistant can run independently.
        </p>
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
