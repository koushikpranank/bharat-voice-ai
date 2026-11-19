import { useState } from "react";
import { Check, Volume2 } from "lucide-react";
import { Api, type Trial } from "./api";

export function TrialReviewCard({
  trial,
  voiceId,
  api,
  reviewer,
  busy,
  onListen,
  onSave,
}: {
  trial: Trial;
  voiceId: string;
  api: Api;
  reviewer: boolean;
  busy: boolean;
  onListen: () => void;
  onSave: (fn: () => Promise<void>) => void;
}) {
  const [score, setScore] = useState(String(trial.naturalness || 3)),
    [identity, setIdentity] = useState(trial.identity_approved),
    [pronunciation, setPronunciation] = useState(trial.pronunciation_approved);
  return (
    <div className="trial-review-card">
      <div className="trial-row">
        <div>
          <strong>{trial.language_code}</strong>
          <p lang={trial.language_code}>
            {trial.text ||
              "Expected text unavailable for this older trial; regenerate it."}
          </p>
          <p>
            {trial.reviewer
              ? `Reviewed by ${trial.reviewer} · ${trial.naturalness}/5`
              : "Awaiting human listening review"}
          </p>
        </div>
        <button className="secondary" disabled={busy} onClick={onListen}>
          <Volume2 size={16} aria-hidden="true" />
          Listen
        </button>
      </div>
      <fieldset disabled={busy || !reviewer}>
        <legend>Listening assessment</legend>
        <label className="rating-field">
          Naturalness (1–5)
          <input
            type="number"
            min="1"
            max="5"
            step="0.1"
            value={score}
            onChange={(e) => setScore(e.target.value)}
          />
        </label>
        <label className="check-label">
          <input
            type="checkbox"
            checked={identity}
            onChange={(e) => setIdentity(e.target.checked)}
          />
          The generated speaker identity is acceptable.
        </label>
        <label className="check-label">
          <input
            type="checkbox"
            checked={pronunciation}
            onChange={(e) => setPronunciation(e.target.checked)}
          />
          Pronunciation matches the expected words.
        </label>
        <button
          className="secondary"
          disabled={!trial.text}
          onClick={() =>
            onSave(async () => {
              await api.request(
                `/v1/voices/${voiceId}/trials/${trial.id}/review`,
                "POST",
                {
                  naturalness: Number(score),
                  identity_approved: identity,
                  pronunciation_approved: pronunciation,
                },
              );
            })
          }
        >
          <Check size={16} aria-hidden="true" />
          Save listening review
        </button>
      </fieldset>
    </div>
  );
}
