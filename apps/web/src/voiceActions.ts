import type { Voice } from "./api";

export function voiceActions({
  voice,
  role,
  language,
  style,
  ttsConfigured,
  internal = false,
}: {
  voice: Voice | undefined;
  role: string;
  language: string;
  style: string;
  ttsConfigured: boolean;
  internal?: boolean;
}) {
  let consentReason: string | null = null;
  if (!voice) consentReason = "Select a voice profile first.";
  else if (voice.status === "revoked" || voice.consent.status === "revoked")
    consentReason =
      "Consent was revoked. Create a new enrollment before using this voice.";
  else if (voice.consent.status === "missing")
    consentReason = internal
      ? "Confirm speaker permission once in Voice studio."
      : "In Voice studio, record the speaker’s permission and have a separate reviewer verify it.";
  else if (voice.consent.status !== "verified")
    consentReason = internal
      ? "Confirm speaker permission once in Voice studio."
      : "Speaker permission is awaiting independent verification. Connect with the reviewer credential to verify it in Voice studio.";

  const exportReason =
    (!internal && consentReason) ||
    (!["admin", "enroller"].includes(role)
      ? "Export requires an admin or enroller credential. Switch credentials in Connection."
      : null);

  const referenceReady = voice?.recordings.some(
    (recording) =>
      recording.language_code === language &&
      recording.qc_status === "approved" &&
      recording.transcript_verified &&
      (recording.style === style || recording.style === "neutral"),
  );
  const trialReason =
    consentReason ||
    (!["admin", "enroller", "reviewer"].includes(role)
      ? "Trial generation requires an admin, enroller or reviewer credential."
      : !referenceReady
        ? "Save and analyze a recording in this language with a verified transcript and a matching or neutral style."
        : !ttsConfigured
          ? "Configure the IndicF5 TTS worker before generating speech. See Connection and the setup runbook."
          : null);
  const synthesisReason =
    consentReason ||
    (!["admin", "operator"].includes(role)
      ? "Speech synthesis requires an admin or operator credential."
      : voice?.status !== "active"
        ? internal
          ? "Save a clear recording in Voice studio first."
          : "Activate this voice after its listening trials have passed review."
        : !referenceReady
          ? "This voice needs an approved reference in the selected language and style."
          : !ttsConfigured
            ? "Configure the IndicF5 TTS worker before generating speech."
            : null);
  return { exportReason, trialReason, synthesisReason };
}
