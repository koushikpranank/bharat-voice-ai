import assert from "node:assert/strict";
import { test } from "node:test";
import { localWorkspaceRequest, workspaceCredential } from "../server/workspaceAccess.mjs";
import { Api } from "../.test/api.js";

test("the workspace server selects its configured key without a browser login", () => {
  assert.equal(workspaceCredential({ API_KEYS: JSON.stringify({ local: { role: "admin" }, review: { role: "reviewer" } }) }), "local");
  assert.equal(workspaceCredential({ STUDIO_API_KEY: "explicit" }), "explicit");
  assert.throws(() => workspaceCredential({ API_KEYS: "{}" }), /Configure/);
  assert.throws(() => workspaceCredential({ API_KEYS: JSON.stringify({ a: { role: "admin" }, b: { role: "admin" } }) }), /Configure/);
});

test("only same-origin requests to loopback hosts can use automatic workspace access", () => {
  assert.equal(localWorkspaceRequest({ host: "127.0.0.1:5173", origin: "http://127.0.0.1:5173" }), true);
  assert.equal(localWorkspaceRequest({ host: "localhost:5173", "sec-fetch-site": "same-origin" }), true);
  for (const headers of [
    { host: "127.0.0.1:5173", origin: "https://evil.invalid" },
    { host: "127.0.0.1:5173", "sec-fetch-site": "cross-site" },
    { host: "evil.invalid:5173" },
    { host: "127.0.0.1:5173", origin: "null" },
  ]) assert.equal(localWorkspaceRequest(headers), false);
});

test("the browser API client sends no workspace secret", async () => {
  const previous = globalThis.fetch;
  globalThis.fetch = async (path, options) => {
    assert.equal(options.headers.Authorization, undefined);
    return new Response(path.includes("media") ? "audio bytes" : JSON.stringify({ status: "ok" }));
  };
  try {
    const api = new Api();
    assert.equal((await api.request("/v1/me")).status, "ok");
    await api.blob("/v1/media/test");
  } finally { globalThis.fetch = previous; }
});

test("standard speech posts only text and language and receives downloadable audio", async () => {
  const previous = globalThis.fetch;
  globalThis.fetch = async (path, options) => {
    assert.equal(path, "/v1/tts/standard");
    assert.equal(options.method, "POST");
    assert.equal(options.headers["Content-Type"], "application/json");
    assert.equal(options.headers.Authorization, undefined);
    assert.deepEqual(JSON.parse(options.body), { text: "నమస్కారం", language_code: "te-IN" });
    return new Response("test wave bytes", { headers: { "Content-Type": "audio/wav" } });
  };
  try {
    const audio = await new Api().blob("/v1/tts/standard", "POST", { text: "నమస్కారం", language_code: "te-IN" });
    assert.equal(audio.type, "audio/wav");
    assert.equal(await audio.text(), "test wave bytes");
  } finally { globalThis.fetch = previous; }
});

test("standard speech errors preserve setup guidance", async () => {
  const previous = globalThis.fetch;
  globalThis.fetch = async () => new Response(JSON.stringify({ detail: "Standard Telugu voice is not installed" }), { status: 503 });
  try {
    await assert.rejects(new Api().blob("/v1/tts/standard", "POST", { text: "నమస్కారం" }), /not installed/);
  } finally { globalThis.fetch = previous; }
});

test("delivery selection sends the unchanged text and explicit style", async () => {
  const previous = globalThis.fetch;
  const text = "నమస్కారం. మీకు ఎలా సహాయం చేయగలను?";
  globalThis.fetch = async (path, options) => {
    assert.deepEqual(JSON.parse(options.body), { text, language_code: "te-IN", delivery: "calm" });
    return new Response("test audio");
  };
  try {
    await new Api().blob("/v1/tts/standard", "POST", { text, language_code: "te-IN", delivery: "calm" });
  } finally { globalThis.fetch = previous; }
});

test("mood-aware speech exposes actual response metadata with the audio", async () => {
  const previous = globalThis.fetch;
  globalThis.fetch = async (_, options) => {
    assert.equal(JSON.parse(options.body).mood, "auto");
    return new Response("test audio", { headers: { "X-Text-Sentiment": "negative", "X-Delivery-Profile": "empathetic" } });
  };
  try {
    let observed;
    const audio = await new Api().blob("/v1/tts/standard", "POST", { text: "నా సమస్య ఇంకా పరిష్కారం కాలేదు", language_code: "te-IN", mood: "auto" },
      (headers) => { observed = headers.get("X-Delivery-Profile"); });
    assert.equal(observed, "empathetic");
    assert.equal(await audio.text(), "test audio");
  } finally { globalThis.fetch = previous; }
});

test("pronunciation validation identifies the rule without exposing raw error internals", async () => {
  const previous = globalThis.fetch;
  const message = "This hint does not match the Telugu word. Enter Telugu spelling or a matching phonetic hint.";
  globalThis.fetch = async () => new Response(JSON.stringify({ detail: [{
    type: "value_error", loc: ["body", "pronunciations", 0], msg: `Value error, ${message}`,
    input: { word: "నమస్కారం", say_as: "hello" }, ctx: { error: {} },
  }] }), { status: 422 });
  try {
    await assert.rejects(new Api().blob("/v1/tts/standard", "POST", {}), (error) => {
      assert.equal(error.message, `Pronunciation rule 1: ${message}`);
      assert.ok(!error.message.includes('"ctx"'));
      assert.ok(!error.message.includes('"input"'));
      return true;
    });
  } finally { globalThis.fetch = previous; }
});

test("malformed validation details use the normal request error fallback", async () => {
  const previous = globalThis.fetch;
  globalThis.fetch = async () => new Response(JSON.stringify({ detail: [null, { msg: {} }] }), { status: 422 });
  try {
    await assert.rejects(new Api().request("/v1/test"), /^Error: Request failed$/);
  } finally { globalThis.fetch = previous; }
});
