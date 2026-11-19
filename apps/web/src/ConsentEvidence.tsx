import { useState } from "react";
import { Api } from "./api";

export function ConsentEvidence({
  api,
  voiceId,
  onError,
}: {
  api: Api;
  voiceId: string;
  onError: (error: string) => void;
}) {
  const [evidence, setEvidence] = useState<{
    scope: string;
    evidence: string;
    attested_by: string;
  } | null>(null);
  return (
    <div>
      <button
        className="text-button"
        onClick={() => {
          void api
            .request<{ scope: string; evidence: string; attested_by: string }>(
              `/v1/voices/${voiceId}/consent`,
            )
            .then(setEvidence)
            .catch((error) => onError(error.message));
        }}
      >
        Inspect permission scope & evidence
      </button>
      {evidence && (
        <div className="script-hint">
          <strong>Scope</strong>
          <p>{evidence.scope}</p>
          <strong>Recorded evidence · {evidence.attested_by}</strong>
          <p>{evidence.evidence}</p>
          <small>
            Independently verify actual speaker control. A written statement
            alone is not proof of identity.
          </small>
        </div>
      )}
    </div>
  );
}
