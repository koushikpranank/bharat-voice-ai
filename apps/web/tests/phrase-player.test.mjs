import test from 'node:test';
import assert from 'node:assert/strict';
import { PhrasePlayer, readPhrases } from '../.test/phrasePlayer.js';

test('fragmented UTF-8 NDJSON is decoded before phrase callbacks', async () => {
  const input = new TextEncoder().encode('{"type":"audio","audio_base64":"తెలుగు"}\n{"type":"done"}\n');
  const events = [];
  const stream = new ReadableStream({
    start(controller) {
      for (let i = 0; i < input.length; i += 2) controller.enqueue(input.slice(i, i + 2));
      controller.close();
    },
  });
  await readPhrases(new Response(stream), async (event) => { events.push(event); });
  assert.equal(events[0].audio_base64, 'తెలుగు');
  assert.equal(events.at(-1).type, 'done');
});

test('a truncated voice stream reports incomplete delivery', async () => {
  const response = new Response('{"type":"audio","audio_base64":"AA=="}\n');
  await assert.rejects(readPhrases(response, async () => {}), /before completion/);
});

test('stop invalidates decoding and stops already scheduled audio', async () => {
  const previous = globalThis.AudioContext;
  let resolveDecode;
  const nodes = [];
  class Context {
    currentTime = 1;
    destination = {};
    async resume() {}
    decodeAudioData() { return new Promise((resolve) => { resolveDecode = resolve; }); }
    createBufferSource() {
      const node = { stopCount: 0, connect() {}, disconnect() {}, start(at) { this.at = at; }, stop() { this.stopCount++; } };
      nodes.push(node);
      return node;
    }
    async close() {}
  }
  globalThis.AudioContext = Context;
  try {
    const player = new PhrasePlayer();
    await player.ready();
    const late = player.append('AA==');
    player.stop();
    resolveDecode({ duration: 2 });
    await late;
    assert.equal(nodes.length, 0);
    const first = player.append('AA==');
    resolveDecode({ duration: 2 });
    await first;
    const second = player.append('AA==');
    resolveDecode({ duration: 2 });
    await second;
    assert.ok(nodes[1].at >= nodes[0].at + 2);
    player.stop();
    assert.deepEqual(nodes.map((node) => node.stopCount), [1, 1]);
    player.close();
  } finally {
    globalThis.AudioContext = previous;
  }
});
