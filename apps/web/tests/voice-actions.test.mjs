import assert from "node:assert/strict";
import { test } from "node:test";
import { voiceActions } from "../.test/voiceActions.js";
import { Api } from "../.test/api.js";

const reference = { language_code: "te-IN", style: "neutral", qc_status: "approved", transcript_verified: true };
const profile = { status: "enrolling", consent: { status: "verified" }, recordings: [reference] };
const options = { voice: profile, role: "admin", language: "te-IN", style: "calm", ttsConfigured: true };

test("a draft with no consent cannot export or generate trials", () => {
  const result = voiceActions({ ...options, voice: { ...profile, status: "draft", consent: { status: "missing" }, recordings: [] } });
  assert.match(result.exportReason, /speaker’s permission/);
  assert.match(result.trialReason, /separate reviewer/);
});

test("pending and revoked consent never enable protected actions", () => {
  for (const status of ["pending", "revoked"]) {
    const result = voiceActions({ ...options, voice: { ...profile, consent: { status } } });
    assert.ok(result.exportReason);
    assert.ok(result.trialReason);
    assert.ok(result.synthesisReason);
  }
});

test("independent reviewers can generate trials but cannot export or synthesize", () => {
  const result = voiceActions({ ...options, role: "reviewer" });
  assert.equal(result.trialReason, null);
  assert.match(result.exportReason, /admin or enroller/);
  assert.match(result.synthesisReason, /admin or operator/);
});

test("neutral references can serve other styles only in the same language", () => {
  assert.equal(voiceActions(options).trialReason, null);
  assert.match(voiceActions({ ...options, language: "hi-IN" }).trialReason, /Save and analyze/);
  assert.match(voiceActions({ ...options, voice: { ...profile, recordings: [{ ...reference, style: "friendly" }] } }).trialReason, /Save and analyze/);
});

test("pending QC or unverified transcripts do not enable trials", () => {
  for (const change of [{ qc_status: "pending" }, { transcript_verified: false }]) {
    assert.match(voiceActions({ ...options, voice: { ...profile, recordings: [{ ...reference, ...change }] } }).trialReason, /Save and analyze/);
  }
});

test("worker configuration blocks speech but does not block an authorized export", () => {
  const result = voiceActions({ ...options, ttsConfigured: false });
  assert.equal(result.exportReason, null);
  assert.match(result.trialReason, /reference-voice worker/);
});

test("regular synthesis additionally requires activation and an allowed role", () => {
  assert.match(voiceActions(options).synthesisReason, /Activate/);
  const active = { ...profile, status: "active" };
  assert.equal(voiceActions({ ...options, voice: active }).synthesisReason, null);
  assert.equal(voiceActions({ ...options, voice: active, role: "operator" }).synthesisReason, null);
  assert.ok(voiceActions({ ...options, voice: active, role: "operator" }).trialReason);
});

test("download failures preserve the API's specific consent error", async () => {
  const previous = globalThis.fetch;
  globalThis.fetch = async () => new Response(JSON.stringify({ detail: "Verified, current speaker consent is required" }), { status: 403 });
  try {
    await assert.rejects(new Api("test").blob("/v1/voices/test/export"), { message: "Verified, current speaker consent is required" });
  } finally { globalThis.fetch = previous; }
});

test("non-JSON failures retain a useful download error", async () => {
  const previous = globalThis.fetch;
  globalThis.fetch = async () => new Response("Unavailable", { status: 503 });
  try {
    await assert.rejects(new Api("test").blob("/v1/media/test"), /Audio or export unavailable/);
  } finally { globalThis.fetch = previous; }
});

test("internal drafts can export while voice use needs one speaker confirmation", () => {
  const voice = { ...profile, status: "draft", consent: { status: "missing" }, recordings: [] };
  const result = voiceActions({ ...options, voice, internal: true });
  assert.equal(result.exportReason, null);
  assert.match(result.synthesisReason, /Confirm speaker permission once/);
  assert.doesNotMatch(result.synthesisReason, /reviewer/);
});

test("internal saved voices need no listening-trial quota", () => {
  const result = voiceActions({ ...options, voice: { ...profile, status: "active" }, internal: true });
  assert.equal(result.synthesisReason, null);
  assert.equal(result.trialReason, null);
});
