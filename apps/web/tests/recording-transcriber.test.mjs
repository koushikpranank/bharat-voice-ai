import assert from "node:assert/strict";
import { test } from "node:test";
import { RecordingTranscriber } from "../.test/recordingTranscriber.js";

function harness(request) {
  const view = { text: "Previous recording", status: "idle", error: "", updates: [] };
  const transcriber = new RecordingTranscriber({ request }, Object.fromEntries(["text", "status", "error"].map(key => [key, value => {
    view[key] = value; view.updates.push([key, value]);
  }])));
  return { view, transcriber };
}
const audio = () => new Blob(["test audio bytes"], { type: "audio/webm" });

test("new recording sends audio and selected language, and fills the transcript", async () => {
  const { view, transcriber } = harness(async (path, method, body, signal) => {
    assert.equal(path, "/v1/stt/transcribe"); assert.equal(method, "POST");
    assert.equal(body.get("language_code"), "te-IN"); assert.equal(body.get("file").type, "audio/webm");
    assert.equal(signal.aborted, false); return { text: "  నమస్కారం  " };
  });
  await transcriber.transcribe(audio(), "te-IN");
  assert.equal(view.text, "నమస్కారం"); assert.equal(view.status, "ready");
  assert.ok(view.updates.some(([key, value]) => key === "status" && value === "transcribing"));
});

test("failures keep audio usable and expose a retryable error", async () => {
  const { view, transcriber } = harness(async () => { throw new Error("STT service unavailable"); });
  await transcriber.transcribe(audio(), "hi-IN");
  assert.equal(view.status, "error"); assert.equal(view.error, "STT service unavailable"); assert.equal(view.text, "");
});

test("retry can recover from a failed transcription", async () => {
  let attempts = 0;
  const { view, transcriber } = harness(async () => { if (++attempts === 1) throw new Error("Timed out"); return { text: "Recovered transcript" }; });
  await transcriber.transcribe(audio(), "ta-IN"); await transcriber.transcribe(audio(), "ta-IN");
  assert.equal(view.status, "ready"); assert.equal(view.error, ""); assert.equal(view.text, "Recovered transcript");
});

test("a replaced recording aborts and ignores the older result", async () => {
  const requests = [];
  const { view, transcriber } = harness((path, method, form, signal) => new Promise(resolve => requests.push({ resolve, signal })));
  const old = transcriber.transcribe(audio(), "te-IN"); const latest = transcriber.transcribe(audio(), "kn-IN");
  assert.equal(requests[0].signal.aborted, true);
  requests[1].resolve({ text: "Latest recording" }); await latest;
  requests[0].resolve({ text: "Stale recording" }); await old;
  assert.equal(view.text, "Latest recording");
});

test("manual editing or leaving the view prevents late transcription updates", async () => {
  let finish;
  const { view, transcriber } = harness(() => new Promise(resolve => { finish = resolve; }));
  const pending = transcriber.transcribe(audio(), "ml-IN"); transcriber.cancel();
  view.text = "Manually corrected text";
  const count = view.updates.length; finish({ text: "Late model output" }); await pending;
  assert.equal(view.text, "Manually corrected text"); assert.equal(view.updates.length, count);
});

test("empty recognition is an explicit error rather than fabricated words", async () => {
  const { view, transcriber } = harness(async () => ({ text: " " }));
  await transcriber.transcribe(audio(), "te-IN");
  assert.equal(view.status, "error"); assert.match(view.error, /No speech/); assert.equal(view.text, "");
});

test("a valid no-audio response shows actionable microphone guidance", async () => {
  const { view, transcriber } = harness(async () => ({ text: "", status: "no_audio", message: "Choose your physical microphone and unmute it." }));
  await transcriber.transcribe(audio(), "te-IN");
  assert.equal(view.status, "error"); assert.equal(view.error, "Choose your physical microphone and unmute it.");
});

test("empty blobs are never sent to the transcription API", async () => {
  let requests=0;
  const { view, transcriber } = harness(async () => {requests++;return {text:"Unexpected"};});
  await transcriber.transcribe(new Blob(), "te-IN");
  assert.equal(requests,0);assert.match(view.error,/empty/);
});

test("native script, mixed English, repetitions and punctuation are not rewritten", async () => {
  const spoken = "హలో! హాయ్! నేను నేను కౌశిక్. ఇది మా voice-cloning app. ధన్యవాదాలు!";
  const { view, transcriber } = harness(async () => ({ text: spoken }));
  await transcriber.transcribe(audio(), "te-IN");
  assert.equal(view.text, spoken);
});

test("optional spelling hints are sent as hints without an English translation request", async () => {
  const { view, transcriber } = harness(async (path, method, body) => {
    assert.equal(body.get("spelling_hints"), "కౌశిక్, Bharat Voice");
    assert.equal(body.get("task"), null);
    return { text: "నమస్కారం" };
  });
  await transcriber.transcribe(audio(), "te-IN", "  కౌశిక్, Bharat Voice  ");
  assert.equal(view.text, "నమస్కారం");
});

test("blank spelling hints are omitted", async () => {
  const { transcriber } = harness(async (path, method, body) => {
    assert.equal(body.has("spelling_hints"), false);
    return { text: "నమస్కారం" };
  });
  await transcriber.transcribe(audio(), "te-IN", "   ");
});
