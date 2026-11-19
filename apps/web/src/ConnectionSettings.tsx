import { useState } from "react";
import { Api, type Capabilities } from "./api";
import { type RunAction } from "./StudioFields";

export function ConnectionSettings({
  connected,
  role,
  capabilities,
  busy,
  run,
  onConnect,
  onDisconnect,
  api,
}: {
  connected: boolean;
  role: string;
  capabilities: Capabilities | null;
  busy: boolean;
  run: RunAction;
  onConnect: (key: string) => Promise<void>;
  onDisconnect: () => void;
  api: Api;
}) {
  const [key, setKey] = useState(""),
    [audit, setAudit] = useState<
      { id: string; action: string; timestamp: number }[]
    >([]);
  return (
    <div className="studio-grid">
      <section className="panel">
        <h2>Workspace access</h2>
        <p>Use your team credential from the local .env file.</p>
        <form
          onSubmit={(event) => {
            event.preventDefault();
            void run(async () => {
              await onConnect(key.trim());
              setKey("");
            });
          }}
        >
          <label>
            Team credential
            <input
              type="password"
              autoComplete="off"
              value={key}
              onChange={(event) => setKey(event.target.value)}
              required
              placeholder="Paste your credential"
            />
          </label>
          <div className="button-row">
            <button className="primary" disabled={busy || !key.trim()}>
              {busy
                ? "Connecting…"
                : connected
                  ? "Update connection"
                  : "Connect"}
            </button>
            {connected && (
              <button
                type="button"
                className="secondary"
                onClick={onDisconnect}
              >
                Disconnect
              </button>
            )}
          </div>
        </form>
        <p className="muted">
          {connected ? `Connected as ${role}. ` : ""}Your credential stays in
          this tab and clears when you reload.
        </p>
      </section>
      <section className="panel">
        <h2>Engines</h2>
        <p>Connections are managed on the API server.</p>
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
          Voice generation needs an IndicF5 worker. The local recognition and
          text engines can run independently.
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
      {connected && ["admin", "reviewer"].includes(role) && (
        <details className="panel advanced-panel">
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
