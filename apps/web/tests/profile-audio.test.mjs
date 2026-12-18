import assert from "node:assert/strict";
import { test } from "node:test";
import { pcmWave } from "../.test/profileAudio.js";

test("telephony PCM gets a playable mono WAV header without changing samples", async () => {
  const pcm = new Int16Array([0, 300, -300, 32767, -32768]);
  const blob = await pcmWave(new Blob([pcm]), 8000);
  const bytes = await blob.arrayBuffer();
  const header = new DataView(bytes);
  assert.equal(new TextDecoder().decode(bytes.slice(0, 4)), "RIFF");
  assert.equal(header.getUint16(22, true), 1);
  assert.equal(header.getUint32(24, true), 8000);
  assert.equal(header.getUint16(34, true), 16);
  assert.equal(header.getUint32(40, true), pcm.byteLength);
  assert.deepEqual(new Int16Array(bytes.slice(44)), pcm);
});

test("truncated PCM is rejected instead of played as a broken sample", async () => {
  await assert.rejects(pcmWave(new Blob([new Uint8Array([1, 2, 3])]), 8000), /Incomplete/);
});
