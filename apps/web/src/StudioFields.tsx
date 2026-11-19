import type { Language, Voice } from "./api";

export type RunAction = (task: () => Promise<void>) => Promise<void>;
export function VoiceSelect({
  voices,
  value,
  onChange,
}: {
  voices: Voice[];
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <label>
      Voice
      <select value={value} onChange={(event) => onChange(event.target.value)}>
        <option value="">Choose a voice</option>
        {voices.map((voice) => (
          <option key={voice.id} value={voice.id}>
            {voice.name}
          </option>
        ))}
      </select>
    </label>
  );
}
export function LanguageSelect({
  languages,
  value,
  onChange,
}: {
  languages: Language[];
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <label>
      Language
      <select value={value} onChange={(event) => onChange(event.target.value)}>
        {languages.map((language) => (
          <option key={language.language_code} value={language.language_code}>
            {language.name} · {language.native}
          </option>
        ))}
      </select>
    </label>
  );
}
export async function downloadFile(
  api: import("./api").Api,
  path: string,
  name: string,
) {
  downloadBlob(await api.blob(path), name);
}
export function downloadBlob(blob: Blob, name: string) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
